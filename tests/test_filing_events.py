import numpy as np
import pandas as pd

from storage import SqliteStore
from validation.filing_events import filing_study


def _px(days, shocks=None, seed=0):
    rng = np.random.default_rng(seed)
    r = rng.normal(0, 0.01, len(days))
    for i, k in (shocks or {}).items():
        r[i] += k
    return pd.DataFrame({"Close": 100 * np.exp(np.cumsum(r))}, index=days)


def test_planted_big_moves_on_one_type_only(tmp_path):
    days = pd.bdate_range("2022-01-03", periods=700)
    # 40 'earnings' announcements each followed by a 6% shock; 40 'meeting' ones with nothing
    ev_days = list(range(20, 660, 16))[:40], list(range(28, 668, 16))[:40]
    shocks = {i: (0.06 if k % 2 else -0.06) for k, i in enumerate(ev_days[0])}
    px, bench = _px(days, shocks, seed=1), _px(days, seed=2)  # independent noise, so the market adjustment is not trivial
    store = SqliteStore(tmp_path / "t.db", use_vec=False)
    docs = []
    for typ, idxs in zip(("earnings", "meeting"), ev_days):
        for i in idxs:
            ts = (days[i] + pd.Timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")  # 10:00 Beijing: before the close
            docs.append({"sha256": f"{typ}{i}", "source": "filing:cninfo", "kind": "archive", "title": typ, "snippet": typ,
                         "published_at": ts, "fetched_at": ts, "known_at": ts, "tickers": "600519.SS"})
    store.add_documents(docs)
    loader = lambda sym, a, b: bench if sym == "510300.SS" else px
    res = filing_study(store, loader, "2022-01-01", "2024-12-31", min_n=20, min_pool=30)
    by = {r["type"]: r for r in res["pooled"]}
    assert by["earnings"]["ratio"] > 2.5 and by["earnings"]["fdr_q"] < 0.01
    assert by["meeting"]["ratio"] < 1.6 and by["meeting"]["fdr_q"] > 0.05  # noise stays noise
    assert res["n_tests"] == 2


def test_daily_announcements_are_set_aside_not_called_significant(tmp_path):
    days = pd.bdate_range("2022-01-03", periods=400)
    px, bench = _px(days, seed=1), _px(days, seed=2)
    store = SqliteStore(tmp_path / "t.db", use_vec=False)
    docs = [{"sha256": f"b{i}", "source": "filing:hkexnews", "kind": "archive", "title": "x", "snippet": "share_buyback",
             "published_at": "t", "fetched_at": "t", "known_at": (days[i] + pd.Timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "tickers": "0700.HK"} for i in range(10, 390)]
    store.add_documents(docs)
    res = filing_study(store, lambda s, a, b: bench if s == "^HSI" else px, "2022-01-01", "2024-12-31")
    assert res["pooled"] == [] and res["dense"][0]["type"] == "share_buyback" and res["dense"][0]["share"] > 0.9


def test_events_in_a_calm_regime_are_explained_by_vol_control(tmp_path):
    days = pd.bdate_range("2021-01-04", periods=900)
    rng = np.random.default_rng(5)
    vol = np.where(np.arange(900) % 300 < 100, 0.004, 0.02)  # calm first third of every 300-session cycle
    r = rng.normal(0, 1, 900) * vol
    px = pd.DataFrame({"Close": 100 * np.exp(np.cumsum(r))}, index=days)
    bench = _px(days, seed=9)
    bench["Close"] = 100.0  # flat benchmark: AR = the stock's own 2-day return
    idx = [i for i in range(70, 900, 2) if 65 <= i % 300 < 100][:90]  # announcements late in the calm stretches only
    store = SqliteStore(tmp_path / "t.db", use_vec=False)
    store.add_documents([{"sha256": f"c{i}", "source": "filing:hkexnews", "kind": "archive", "title": "x", "snippet": "calm_type",
                          "published_at": "t", "fetched_at": "t", "tickers": "0700.HK",
                          "known_at": (days[i] + pd.Timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")} for i in idx])
    res = filing_study(store, lambda s, a, b: bench if s == "^HSI" else px, "2021-01-01", "2024-12-31", min_pool=30)
    row = res["pooled"][0]
    assert row["ratio"] < 0.6 and row["fdr_q"] < 0.05          # looks like 'announcements calm the stock'
    assert 0.7 < row["ratio_vol"] < 1.4                          # ...but it is just the regime: gone once vol is controlled
