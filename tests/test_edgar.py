import numpy as np
import pandas as pd

from ingestion.edgar import SUBMISSIONS_URL, TICKER_MAP_URL, list_8k
from validation.edgar_pipeline import run_edgar_study


def _px(n=1500, seed=0, shock_days=()):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2018-01-02", periods=n)
    r = rng.normal(0, 0.01, n)
    for d in shock_days:
        r[d] += 0.05 * rng.choice([-1, 1])
    close = 100 * np.cumprod(1 + r)
    return pd.DataFrame({"Open": close, "High": close, "Low": close, "Close": close, "Volume": 1}, index=idx)


def _fake_fetch(filing_days, idx):
    n = len(filing_days)
    recent = {
        "form": ["8-K"] * n,
        "filingDate": [idx[d].strftime("%Y-%m-%d") for d in filing_days],
        "items": ["2.02,9.01"] * n,
    }
    data = {
        TICKER_MAP_URL: {"0": {"ticker": "FAKE", "cik_str": 123}},
        SUBMISSIONS_URL.format(cik=123): {"filings": {"recent": recent, "files": []}},
    }
    return lambda url: data[url]


def test_list_8k_splits_items():
    idx = pd.bdate_range("2018-01-02", periods=100)
    df = list_8k("FAKE", _fake_fetch([10, 20], idx))
    assert len(df) == 2 and df["items"].iloc[0] == ["2.02", "9.01"]


def test_event_study_detects_big_reactions_and_ignores_quiet_filings():
    days = list(range(100, 1400, 40))
    shocked, quiet = _px(seed=1, shock_days=[d + 1 for d in days]), _px(seed=2)
    bench = _px(seed=3)
    idx = shocked.index
    data = {"FAKE": shocked, "QUIET": quiet, "SPY": bench}
    fetch = _fake_fetch(days, idx)
    res = run_edgar_study(["FAKE"], "2018-01-01", "2024-12-31", fetch, loader=lambda s, a, b: data[s])
    row = res[res["item"] == "2.02"].iloc[0]
    assert row["ratio"] > 2 and row["t_stat"] > 3
    data["FAKE"] = quiet
    res = run_edgar_study(["FAKE"], "2018-01-01", "2024-12-31", fetch, loader=lambda s, a, b: data[s])
    assert abs(res[res["item"] == "2.02"].iloc[0]["t_stat"]) < 3


def test_filings_are_archived_in_the_database_when_a_store_is_given():
    from storage import SqliteStore

    days = list(range(100, 1400, 40))
    px, bench = _px(seed=1), _px(seed=3)
    data = {"FAKE": px, "SPY": bench}
    store = SqliteStore(":memory:", use_vec=False)
    run_edgar_study(["FAKE"], "2018-01-01", "2024-12-31", _fake_fetch(days, px.index), loader=lambda s, a, b: data[s], store=store)
    n = store.conn.execute("SELECT COUNT(*) FROM filings WHERE ticker='FAKE' AND form='8-K'").fetchone()[0]
    assert n >= len(days) - 1  # one (filing, item) row per 8-K item, deduplicated by date


def test_benchmark_follows_the_tickers_market(monkeypatch):
    import validation.edgar_pipeline as ep
    from weighting.watchlist import benchmark_for, market_of

    assert [market_of(s) for s in ("NVDA", "8035.T", "688981.SS", "000001.SZ", "0700.HK")] == ["US", "JP", "CN", "CN", "HK"]
    assert [benchmark_for(s) for s in ("NVDA", "8035.T", "688981.SS", "0700.HK")] == ["SPY", "^N225", "510300.SS", "^HSI"]
    assert benchmark_for("8035.T", {}) == "^N225"  # falls back to the built-in defaults without a markets block

    days = list(range(100, 1400, 40))
    px = _px(seed=1)
    filings = pd.DataFrame({"filing_date": [px.index[d] for d in days], "items": [["2.02"]] * len(days)})
    monkeypatch.setattr(ep, "list_8k", lambda ticker, fetch, start: filings)
    loaded = []

    def loader(sym, a, b):
        loaded.append(sym)
        return px

    res = ep.run_edgar_study(["AAA", "BBB.T", "CCC.HK", "DDD.T"], "2018-01-01", "2024-12-31", None, loader=loader)
    assert sorted(set(res["benchmark"])) == ["SPY", "^HSI", "^N225"]
    assert loaded.count("^N225") == 1  # one download per benchmark, shared by both Japanese tickers
    res = ep.run_edgar_study(["BBB.T"], "2018-01-01", "2024-12-31", None, loader=loader, benchmark="SPY")
    assert set(res["benchmark"]) == {"SPY"}  # explicit override still works


def test_one_unknown_ticker_does_not_abort_the_study(capsys):
    days = list(range(100, 1400, 40))
    px, bench = _px(seed=1), _px(seed=3)
    data = {"FAKE": px, "SPY": bench, "NOPE": px}
    res = run_edgar_study(["NOPE", "FAKE"], "2018-01-01", "2024-12-31", _fake_fetch(days, px.index), loader=lambda s, a, b: data[s])
    assert set(res["ticker"]) == {"FAKE"} and "NOPE skipped" in capsys.readouterr().out
