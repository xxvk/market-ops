import numpy as np
import pandas as pd

from storage import SqliteStore
from validation.doc_events import doc_scorecard, event_day


def _px(n=1500, seed=0, shock_days=(), sign=1):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2018-01-02", periods=n)
    r = rng.normal(0, 0.01, n)
    for d in shock_days:
        r[d] += 0.04 * sign
    close = 100 * np.cumprod(1 + r)
    return pd.DataFrame({"Open": close, "High": close, "Low": close, "Close": close, "Volume": 1}, index=idx)


def _docs(store, source, idx, days, ticker, hour_utc=15):
    store.add_documents([{"sha256": f"{source}{i}", "source": source, "kind": "news", "title": f"t{i}",
                          "known_at": f"{idx[d].strftime('%Y-%m-%d')}T{hour_utc:02d}:00:00Z", "tickers": ticker} for i, d in enumerate(days)])


def test_event_day_respects_the_close_in_local_time():
    idx = pd.bdate_range("2026-11-02", periods=10)  # Mon 2 Nov ..
    assert event_day("2026-11-03T15:00:00Z", idx, "America/New_York", "16:00") == pd.Timestamp("2026-11-03")  # 10:00 ET
    assert event_day("2026-11-03T22:00:00Z", idx, "America/New_York", "16:00") == pd.Timestamp("2026-11-04")  # 17:00 ET
    assert event_day("2026-11-07T15:00:00Z", idx, "America/New_York", "16:00") == pd.Timestamp("2026-11-09")  # Saturday
    assert event_day("2026-11-03T08:00:00Z", idx, "Asia/Tokyo", "15:30") == pd.Timestamp("2026-11-04")  # 17:00 JST: after close
    assert event_day("2026-11-03T05:00:00Z", idx, "Asia/Tokyo", "15:30") == pd.Timestamp("2026-11-03")  # 14:00 JST: before close
    assert event_day("2027-11-03T15:00:00Z", idx, "America/New_York", "16:00") is None  # beyond the price history


def test_scorecard_detects_a_source_that_moves_the_stock_and_ignores_quiet_ones():
    days = list(range(100, 1400, 40))
    shocked, quiet = _px(seed=1, shock_days=days, sign=1), _px(seed=2)
    bench = _px(seed=3)
    data = {"MOVE": shocked, "QUIET": quiet, "SPY": bench}
    s = SqliteStore(":memory:", use_vec=False)
    _docs(s, "feed:a", shocked.index, days, "MOVE")
    _docs(s, "feed:b", quiet.index, days, "QUIET")
    _docs(s, "feed:c", quiet.index, days[:5], "QUIET")  # too few days yet
    rows = {(r["source"], r["ticker"]): r for r in doc_scorecard(s, lambda sym, a, b: data[sym], "2018-01-01", "2026-12-01")}
    a, b, c = rows[("feed:a", "MOVE")], rows[("feed:b", "QUIET")], rows[("feed:c", "QUIET")]
    assert a["status"] == "scored" and a["ratio"] > 2 and a["t_abs"] > 3 and a["mean_ar"] > 0.02 and a["fdr_q_signed"] < 0.05
    assert b["status"] == "scored" and abs(b["t_signed"]) < 3 and b["t_abs"] < 3
    assert c["status"] == "collecting" and c["n_days"] == 5


def test_late_documents_and_missing_prices_are_handled():
    idx = _px().index
    s = SqliteStore(":memory:", use_vec=False)
    s.add_documents([{"sha256": "x", "source": "feed:z", "kind": "late", "known_at": "2026-01-02T15:00:00Z", "tickers": "ZZZ"}])
    s.add_documents([{"sha256": "y", "source": "feed:z", "kind": "news", "known_at": "2026-01-02T15:00:00Z", "tickers": "GONE"}])

    def loader(sym, a, b):
        if sym == "GONE":
            raise ValueError("no data")
        return _px()
    rows = doc_scorecard(s, loader, "2018-01-01", "2026-12-01")
    assert [(r["ticker"], r["status"]) for r in rows] == [("GONE", "no price data")]  # the 'late' doc never counts
