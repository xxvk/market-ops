import zipfile

import pandas as pd

from ingestion import stooq

HEADER = "<TICKER>,<PER>,<DATE>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>,<OPENINT>\n"


def _zip(folder, closes, name="AAPL.US", member="data/daily/us/nasdaq stocks/1/aapl.us.txt"):
    days = pd.bdate_range("2017-12-25", periods=len(closes))
    body = HEADER + "".join(f"{name},D,{d:%Y%m%d},000000,{c},{c},{c},{c},100,0\n" for d, c in zip(days, closes))
    with zipfile.ZipFile(folder / "d_us_txt.zip", "w") as z:
        z.writestr(member, body)
        z.writestr("data/daily/us/nasdaq stocks/1/empty.us.txt", "")
    return days


def test_symbol_names():
    assert [stooq.stooq_name(s) for s in ("MRVL", "BRK-B", "8035.T", "0700.HK", "9988.HK")] == \
        ["mrvl.us", "brk-b.us", "8035.jp", "0700.hk", "9988.hk"]


def test_reads_inside_the_zip_from_the_start_date(tmp_path):
    _zip(tmp_path, [float(100 + i) for i in range(10)])
    files = stooq.index(tmp_path)
    df = stooq.read(files["aapl.us"])
    assert df.index.min() == pd.Timestamp("2018-01-01") and list(df.columns) == ["Open", "High", "Low", "Close", "Volume"]
    assert stooq.read(files["empty.us"]).empty and stooq.index(tmp_path / "nothing") == {}


def test_compare_uses_returns_so_adjustment_levels_do_not_matter():
    days = pd.bdate_range("2024-01-01", periods=100)
    a = pd.Series([100 * 1.001**i for i in range(100)], index=days)
    assert stooq.compare(a, a * 0.5)["bad_share"] == 0.0
    broken = a.copy()
    broken.iloc[50:] *= 0.5  # an unadjusted split shows up as one very different day
    r = stooq.compare(a, broken)
    assert r["days"] == 99 and abs(r["bad_share"] - 1 / 99) < 1e-9


def test_unpacked_folders_are_read_too(tmp_path):
    folder = tmp_path / "daily" / "us" / "nasdaq stocks" / "1"
    folder.mkdir(parents=True)
    (folder / "msft.us.txt").write_text(HEADER + "MSFT.US,D,20180102,000000,1,2,0.5,1.5,100,0\n")
    df = stooq.read(stooq.index(tmp_path)["msft.us"])
    assert df["Close"].tolist() == [1.5] and df.index[0] == pd.Timestamp("2018-01-02")


def test_compare_flags_stale_closes_and_missing_sessions():
    import pandas as pd
    days = pd.bdate_range("2024-01-01", periods=6)
    theirs = pd.Series([100, 101, 85, 86, 87, 88.0], index=days)
    ours = pd.Series([100, 101, 101, 102, 103], index=days[[0, 1, 2, 3, 5]])  # carried the 2024-01-03 close forward, lacks one day
    res = stooq.compare(ours, theirs)
    assert res["stale_ours"] == 1 and res["only_theirs"] == 1 and res["only_ours"] == 0
    honest = pd.Series([100, 101, 85, 86, 87, 88.0], index=days)
    assert stooq.compare(honest, theirs)["stale_ours"] == 0


def _write(folder, rel, rows):
    path = folder / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("<TICKER>,<PER>,<DATE>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>,<OPENINT>\n" + "\n".join(rows))


def test_intervals_with_the_same_file_name_do_not_overwrite_each_other(tmp_path):
    _write(tmp_path, "daily/us/aapl.us.txt", ["AAPL.US,D,20261214,000000,1,1,1,1,10,0"])
    _write(tmp_path, "hourly/us/aapl.us.txt", ["AAPL.US,60,20261214,220000,2,2,2,2,10,0"])
    _write(tmp_path, "5 min/us/aapl.us.txt", ["AAPL.US,5,20260720,153000,3,3,3,3,10,0"])
    assert [float(stooq.read(stooq.index(tmp_path, i)["aapl.us"])["Close"].iat[0]) for i in stooq.INTERVALS] == [1, 2, 3]
    # Warsaw -> UTC bar end, winter and summer
    assert str(stooq.read(stooq.index(tmp_path, "hourly")["aapl.us"]).index[0]) == "2026-12-14 21:00:00+00:00"
    assert str(stooq.read(stooq.index(tmp_path, "5 min")["aapl.us"]).index[0]) == "2026-07-20 13:35:00+00:00"


def test_macro_is_not_available_on_its_period_date(tmp_path):
    _write(tmp_path, "daily/macro/us/cpiyus.m.txt", ["CPIYUS.M,D,20261130,000000,3,3,3,3,0,0"])
    row = stooq.macro("cpiyus.m", lag_days=30, folder=tmp_path).iloc[0]
    assert row["value"] == 3 and str(row["available"].date()) == "2026-12-30"
