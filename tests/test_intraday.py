from datetime import datetime, timezone

import pandas as pd

from ingestion.intraday import collect
from storage import SqliteStore

TODAY = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)


def _fake(calls):
    def history(symbol, start, end, interval):
        calls.append((start, end))
        idx = pd.date_range(f"{start} 14:30", periods=3, freq="min", tz="UTC").tz_convert("America/New_York")
        return pd.DataFrame({"Open": [83.0, 111.5, 111.0], "High": [83, 115, 112], "Low": [83, 110, 110],
                             "Close": [83.0, 111.1, 111.7], "Volume": [0, 140_000_000, 20_000_000]}, index=idx)
    return history


def test_collect_chunks_by_seven_days_and_stores_utc():
    s, calls = SqliteStore(":memory:", use_vec=False), []
    r = collect(s, "NEWCO", "1m", listing="2026-11-19", history=_fake(calls), today=TODAY)
    assert calls[0] == ("2026-11-19", "2026-11-26") and calls[1][0] == "2026-11-26"  # 7-day requests
    assert r["total"] == r["added"] == 3 * len(calls) and r["first"] == "2026-11-19T14:30:00Z"
    assert s.bars("NEWCO", "1m")[1][4] == 111.1 and r["listing_beyond_yahoo_window"] is False


def test_collect_is_idempotent_and_resumes_from_last_stored_day():
    s, calls = SqliteStore(":memory:", use_vec=False), []
    collect(s, "NEWCO", "1m", listing="2026-11-19", history=_fake(calls), today=TODAY)
    n = s.bar_range("NEWCO", "1m")[2]
    calls.clear()
    r = collect(s, "NEWCO", "1m", listing="2026-11-19", history=_fake(calls), today=TODAY)
    assert s.bar_range("NEWCO", "1m")[2] == n and r["added"] == 0  # same bars not duplicated
    assert calls[0][0] >= "2026-11-26"  # resumed near the end, not from the listing day


def test_listing_older_than_yahoo_window_is_flagged_and_clamped():
    s, calls = SqliteStore(":memory:", use_vec=False), []
    r = collect(s, "OLDCO", "1m", listing="2026-06-12", history=_fake(calls), today=TODAY)
    assert r["listing_beyond_yahoo_window"] is True and calls[0][0] == "2026-11-01"


def test_nan_close_rows_are_dropped():
    s = SqliteStore(":memory:", use_vec=False)

    def history(symbol, start, end, interval):
        idx = pd.date_range("2026-11-30 14:30", periods=2, freq="min", tz="UTC")
        return pd.DataFrame({"Open": [1.0, None], "High": [1.0, None], "Low": [1.0, None], "Close": [1.0, None], "Volume": [5, None]}, index=idx)

    collect(s, "X", "1m", history=history, today=TODAY)
    assert s.bar_range("X", "1m")[2] == 1
