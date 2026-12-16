import pandas as pd

from ingestion import stooq_patch

DAYS = pd.bdate_range("2024-01-01", periods=5)


def _frame(closes, days=DAYS):
    return pd.DataFrame({c: [float(x) for x in closes] for c in ("Open", "High", "Low", "Close", "Volume")}, index=days)


def _archive(tmp_path, closes, days=DAYS):
    rows = [f"0001.HK,D,{d:%Y%m%d},000000,{c},{c},{c},{c},10,0" for d, c in zip(days, closes)]
    (tmp_path / "0001.hk.txt").write_text("<TICKER>,<PER>,<DATE>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>,<OPENINT>\n" + "\n".join(rows))
    return tmp_path


def test_stale_close_takes_stooq_return_on_our_level(tmp_path):
    ours = _frame([100, 100, 90, 91, 92])          # 2024-01-02 carried forward
    folder = _archive(tmp_path, [50, 40, 45, 45.5, 46])  # other adjustment base: half our level
    out = stooq_patch.patch_bad_hk("0001.HK", ours, folder)
    assert out["Close"].tolist() == [100, 80, 90, 91, 92] and ours["Close"].iat[1] == 100


def test_nothing_changes_outside_the_rule(tmp_path):
    ours = _frame([100, 100, 101, 101, 101])
    # day 2: only 2 % move; day 4: Stooq lacks day 3, so the sessions are not consecutive; day 5: Stooq's last bar
    folder = _archive(tmp_path, [100, 102, 120, 150], DAYS[[0, 1, 3, 4]])
    assert stooq_patch.patch_bad_hk("0001.HK", ours, folder)["Close"].tolist() == ours["Close"].tolist()


def test_other_markets_are_never_touched(tmp_path):
    ours = _frame([100, 100, 90, 91, 92])
    folder = _archive(tmp_path, [100, 80, 90, 91, 92])
    assert stooq_patch.patch_bad_hk("MRVL", ours, folder) is ours


def test_wrong_close_that_reverses_next_day_is_replaced(tmp_path):
    ours = _frame([100, 100.2, 76, 77, 78])                 # day 2 barely moved, day 3 carried the whole fall
    folder = _archive(tmp_path, [100, 82, 76, 77, 78])
    out = stooq_patch.patch_bad_hk("0001.HK", ours, folder)
    assert out["Close"].tolist() == [100, 82, 76, 77, 78]


def test_disagreement_that_does_not_reverse_is_left_alone(tmp_path):
    ours = _frame([100, 101, 102, 103, 104])
    folder = _archive(tmp_path, [100, 96, 97, 98, 99])      # one day 5 % apart, the next ones agree
    assert stooq_patch.patch_bad_hk("0001.HK", ours, folder)["Close"].tolist() == ours["Close"].tolist()
