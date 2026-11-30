from datetime import datetime
from zoneinfo import ZoneInfo

from storage import SqliteStore
from validation.extended import coverage, daily_extended

NY = ZoneInfo("America/New_York")


def _bar(y, mo, d, h, mi, price, vol=100):
    ts = datetime(y, mo, d, h, mi, tzinfo=NY).astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (ts, price, price, price, price, vol)


def _rows():
    return [
        _bar(2026, 11, 2, 9, 30, 100.0), _bar(2026, 11, 2, 15, 59, 102.0), _bar(2026, 11, 2, 18, 0, 103.0),  # day 1: close 102, AH 103
        _bar(2026, 11, 3, 5, 0, 104.04), _bar(2026, 11, 3, 8, 59, 104.50, vol=0), _bar(2026, 11, 3, 9, 30, 104.5),
        _bar(2026, 11, 3, 15, 59, 106.0),
    ]


def test_pre_post_and_intraday_features():
    d = daily_extended(_rows())
    day1, day2 = d.iloc[0], d.iloc[1]
    assert abs(day1["post_ret"] - (103 / 102 - 1)) < 1e-12 and day1["pre_ret"] != day1["pre_ret"]  # no earlier close for day 1
    assert abs(day2["pre_ret"] - (104.5 / 102 - 1)) < 1e-12  # last pre-market price counts even with 0 volume (Yahoo's norm)
    assert abs(day2["intraday"] - (106 / 104.5 - 1)) < 1e-12


def test_coverage_reports_accumulation_state():
    s = SqliteStore(":memory:", use_vec=False)
    assert "no data yet" in coverage(s, ["AAA"])
    s.add_bars("AAA", "1m", _rows())
    assert "accumulating" in coverage(s, ["AAA", "BBB"]) and "1/2" in coverage(s, ["AAA", "BBB"])
