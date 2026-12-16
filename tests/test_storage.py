import pytest

from storage import SqliteStore


def _doc(i, title="t"):
    return {"sha256": f"h{i}", "source": "gdelt", "title": f"{title}{i}", "published_at": "2026-01-01"}


def test_documents_dedupe_and_signals_roundtrip():
    s = SqliteStore(":memory:", use_vec=False)
    assert s.add_documents([_doc(1), _doc(2), _doc(1)]) == 2
    s.add_signals([{"source": "gdelt", "domain": "macro", "ticker": "SPY", "ts": "2026-01-02", "score": 0.3}])
    assert s.signals("SPY", "2026-01-01", "2026-02-01")[0]["score"] == 0.3
    s.add_pm_market({"token": "a", "volume": 5, "closed": True}, [("2026-01-01", 0.4), ("2026-01-02", 0.5)])
    assert s.pm_prices("a") == [("2026-01-01", 0.4), ("2026-01-02", 0.5)]
    s.save_report("x", "polymarket", {"ok": 1})
    assert s.stats()["documents"] == 2 and s.stats()["reports"] == 1


def test_vectors_nearest_and_dim_guard():
    s = SqliteStore(":memory:")
    if not s.has_vec:
        pytest.skip("sqlite-vec not loadable here")
    s.add_documents([_doc(1, "apple"), _doc(2, "rocket")])
    s.add_embedding("h1", [1.0, 0.0, 0.0])
    s.add_embedding("h2", [0.0, 1.0, 0.0])
    assert s.similar([0.9, 0.1, 0.0], k=1)[0]["title"] == "apple1"
    with pytest.raises(ValueError):
        s.add_embedding("h1", [1.0, 0.0])


def test_vec_unavailable_message():
    s = SqliteStore(":memory:", use_vec=False)
    with pytest.raises(RuntimeError):
        s.similar([1.0])


def test_polymarket_sync_writes_markets_and_prices(tmp_path):
    from ingestion.polymarket_sync import sync_query
    from tests.test_polymarket import _world

    _, get = _world(True, n=50, n_markets=2)
    s = SqliteStore(":memory:", use_vec=False)
    assert sync_query(s, "q1", get, tmp_path) == (2, 100)
    assert sync_query(s, "q2", get, tmp_path) == (2, 100)  # idempotent rows, merged queries
    st = s.stats()
    assert st["pm_markets"] == 2 and st["pm_prices"] == 100
    assert s.conn.execute("SELECT query FROM pm_markets").fetchone()[0] == "q1|q2"


def test_validation_from_store_matches_api_path(tmp_path):
    from ingestion.polymarket_sync import sync_query
    from tests.test_polymarket import _world
    from validation.polymarket_pipeline import run_polymarket_validation

    cfg = tmp_path / "pm.yaml"
    cfg.write_text("signals:\n  s:\n    query: x\n    target: FAKE\n    direction: 1\n")
    px, get = _world(True, seed=7)
    store = SqliteStore(":memory:", use_vec=False)
    sync_query(store, "x", get, tmp_path / "cache")
    kw = dict(loader=lambda s, a, b: px, config_path=cfg)
    api = run_polymarket_validation(get, "2021-01-01", "2025-12-31", cache_dir=tmp_path / "cache", **kw)
    db = run_polymarket_validation(None, "2021-01-01", "2025-12-31", store=store, **kw)
    assert db[0]["oos_ic"] == api[0]["oos_ic"] and db[0]["markets"] == api[0]["markets"] == 4
    assert db[0]["suggested_prior"] > 0


def test_validation_from_empty_store_explains_fix():
    from validation.polymarket_pipeline import run_polymarket_validation

    with pytest.raises(LookupError, match="polymarket-sync"):
        run_polymarket_validation(None, "2021-01-01", "2025-12-31", store=SqliteStore(":memory:", use_vec=False))


def test_select_markets_filters_and_orients():
    import pandas as pd
    from validation.polymarket_filter import select_markets

    idx = pd.bdate_range("2024-01-01", periods=3)
    h = {t: pd.Series([0.2, 0.4, 0.6], index=idx) for t in "abcd"}
    q = {"a": "US recession in 2025?", "b": "Will Powell say recession?", "c": "Recession by $5T?", "d": "Fed no cut in 2026?"}
    cfg = {"direction": 1, "require": "recession|cut", "exclude": r"\bsay\b|\$\d",
           "direction_rules": [{"pattern": r"\bno\b.*cut", "direction": -1}]}
    out = select_markets(h, q, cfg)
    assert set(out) == {"a", "d"}
    assert out["a"].iloc[1] == 0.4 and abs(out["d"].iloc[1] - 0.6) < 1e-9  # d flipped: 1 - 0.4


def test_db_loader_fetches_once_then_serves_from_db():
    import pandas as pd

    from validation.db_data import db_loader

    calls = []

    def fetch(sym, a, b):
        calls.append(sym)
        idx = pd.bdate_range("2024-01-01", periods=5)
        return pd.DataFrame({"Open": 1.0, "High": 2.0, "Low": 0.5, "Close": 1.5, "Volume": 10}, index=idx)

    s = SqliteStore(":memory:", use_vec=False)
    load = db_loader(s, fetch=fetch)
    a = load("XYZ", "2024-01-01", "2024-02-01")
    b = load("XYZ", "2024-01-01", "2024-02-01")
    assert calls == ["XYZ"] and a.equals(b) and len(a) == 5 and list(a.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert db_loader(s, adjust=False, fetch=fetch)("XYZ", "2024-01-01", "2024-02-01").shape == (5, 5) and calls == ["XYZ", "XYZ"]


def test_archive_tables_roundtrip():
    s = SqliteStore(":memory:", use_vec=False)
    assert s.add_filings("NVDA", [("2024-02-21", "8-K", "2.02"), ("2024-02-21", "8-K", "2.02")]) in (1, 2)
    s.add_news_daily("NVIDIA", [("2024-01-02", -1.2, 300.0)])
    s.add_macro("DGS10", [("2024-01-02", 3.95), ("2024-01-03", 3.91)])
    st = s.stats()
    assert st["filings"] == 1 and st["news_daily"] == 1 and s.macro("DGS10")[1] == ("2024-01-03", 3.91)


def test_one_delisted_market_does_not_abort_the_sync(tmp_path):
    from ingestion.polymarket import SEARCH_URL
    from ingestion.polymarket_sync import sync_query
    from tests.test_polymarket import _world

    _, get = _world(True, n=20, n_markets=3)

    def flaky(url, params):
        if url != SEARCH_URL and params["token_id"] == "tok1":
            raise RuntimeError("410 Client Error: Gone")
        return get(url, params)

    s = SqliteStore(":memory:", use_vec=False)
    assert sync_query(s, "q", flaky, tmp_path) == (3, 40) and s.stats()["pm_markets"] == 2


def test_a_dead_price_endpoint_is_an_error_not_a_quiet_success(tmp_path):
    from ingestion.polymarket import SEARCH_URL
    from ingestion.polymarket_sync import sync_query
    from tests.test_polymarket import _world

    _, get = _world(True, n=20, n_markets=2)

    def dead(url, params):
        if url == SEARCH_URL:
            data = get(url, params)
            for m in data["events"][0]["markets"]:
                m["closed"] = False
            return data
        raise RuntimeError("410 Client Error: Gone")

    with pytest.raises(RuntimeError, match="every open market"):
        sync_query(SqliteStore(":memory:", use_vec=False), "q", dead, tmp_path, refresh=True)
