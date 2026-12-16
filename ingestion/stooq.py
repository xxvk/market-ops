"""Stooq bulk daily archives (https://stooq.com/db/h/), downloaded BY HAND: the site has a bot check that this
project does not work around. Put the files in private/data/stooq/: the zips as downloaded (preferred: they are read
in place, and tens of thousands of small files are slow to sync through iCloud) or the unpacked folders.

Expected file format (Stooq ASCII): <TICKER>,<PER>,<DATE>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>,<OPENINT>
with tickers like aapl.us, 7203.jp, 700.hk. Stooq's dividend adjustment differs from ours, so these prices are
kept apart and used for cross-checking and cold starts, never written into the validation tables (stooq_patch.py repairs
bad HK closes at read time)."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pandas as pd

from weighting.model import PRIVATE_DIR

FOLDER = PRIVATE_DIR / "data" / "stooq"


def stooq_name(symbol: str) -> str:
    """Our yfinance symbol -> Stooq file stem: MRVL -> mrvl.us, BRK-B -> brk-b.us, 8035.T -> 8035.jp, 0700.HK -> 0700.hk (the HK files are zero-padded to 4 digits)."""
    s = symbol.lower()
    if s.endswith(".t"):
        return f"{s[:-2]}.jp"
    if s.endswith(".hk"):
        return f"{s[:-3].lstrip('0').zfill(4)}.hk"
    return s if "." in s else f"{s}.us"


def lookup(files: dict, symbol: str):
    """The archive entry for one of our symbols, or None. Tries the padded HK form first, then the bare one older packs used."""
    name = stooq_name(symbol)
    return files.get(name) or files.get(name.lstrip("0")) if name.endswith(".hk") else files.get(name)


INTERVALS = ("daily", "hourly", "5 min")
WARSAW = "Europe/Warsaw"


Entry = tuple[Path, str | None]  # (zip path, member) or (unpacked text file, None)


def _interval_of(parts) -> str:
    return next((p for p in parts if p in ("5 min", "hourly")), "daily")


def index(folder: Path = FOLDER, interval: str = "daily") -> dict[str, Entry]:
    """stooq name -> where its series is, for ONE interval (INTERVALS), over every zip and unpacked .txt in the folder.
    The three intervals use the same file names, so they must never share an index."""
    if interval not in INTERVALS:
        raise ValueError(f"interval must be one of {INTERVALS}")
    out: dict[str, Entry] = {}
    for path in sorted(folder.glob("*.zip")):
        with zipfile.ZipFile(path) as z:
            for member in z.namelist():
                if member.endswith(".txt") and _interval_of(member.split("/")) == interval:
                    out[member.rsplit("/", 1)[-1][:-4].lower()] = (path, member)
    base = folder / interval if (folder / interval).is_dir() or interval != "daily" else folder
    for path in sorted(base.rglob("*.txt")):  # unpacked archives; newer than any zip entry, so they win
        if _interval_of(path.relative_to(folder).parts) == interval:
            out[path.stem.lower()] = (path, None)
    return out


def read(entry: Entry, start: str = "2018-01-01") -> pd.DataFrame:
    """Daily bars are indexed by date. Intraday bars are indexed by the UTC time the bar ENDS (when its close is known).
    Stooq writes Warsaw time, labels hourly bars by their end and 5-minute bars by their start (checked against each other)."""
    path, member = entry
    if member is None:
        raw = path.read_bytes()
    else:
        with zipfile.ZipFile(path) as z:
            raw = z.read(member)
    if not raw.strip():
        return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"])
    df = pd.read_csv(io.BytesIO(raw))
    df.columns = [c.strip("<>").upper() for c in df.columns]
    day = df["DATE"].astype(str)
    per = str(df["PER"].iat[0])
    if per in ("5", "60"):
        local = pd.to_datetime(day + df["TIME"].astype(str).str.zfill(6), format="%Y%m%d%H%M%S")
        df.index = pd.DatetimeIndex(local).tz_localize(WARSAW, ambiguous="NaT", nonexistent="shift_forward").tz_convert("UTC")
        df = df[df.index.notna()]
        if per == "5":
            df.index = df.index + pd.Timedelta(minutes=5)
    else:
        df.index = pd.to_datetime(day, format="%Y%m%d")
    out = df.rename(columns={"OPEN": "Open", "HIGH": "High", "LOW": "Low", "CLOSE": "Close", "VOL": "Volume"})
    return out[["Open", "High", "Low", "Close", "Volume"]].loc[start:]


def macro(code: str, lag_days: int = 75, folder: Path = FOLDER) -> pd.DataFrame:
    """A macro series such as 'cpiyus.m': `value` by period end, plus `available`, the first date a backtest may use it.
    Stooq dates a figure by the period it describes, NOT by its release, and keeps only the latest revision, so using the
    row date would look ahead. `lag_days` is a deliberately late guess, not a release calendar."""
    entry = index(folder).get(code.lower())
    if not entry:
        raise ValueError(f"no macro series {code}")
    value = read(entry, "1900-01-01")["Close"]
    return pd.DataFrame({"value": value, "available": value.index + pd.Timedelta(days=lag_days)})


def compare(ours: pd.Series, theirs: pd.Series, tolerance: float = 0.01) -> dict:
    """Agreement of daily returns on common dates (returns, not levels: adjustment conventions differ).
    Also: sessions only one side has, and `stale_ours`, days where the other source moved by more than 3 % and our close
    did not move at all, the signature of a data vendor carrying yesterday's price forward on a bad day."""
    joined = pd.concat({"a": ours.pct_change(), "b": theirs.pct_change()}, axis=1, sort=True).dropna()
    gaps = {"only_ours": len(ours.index.difference(theirs.index)), "only_theirs": len(theirs.index.difference(ours.index)),
            "ours_ends": ours.index.max(), "theirs_ends": theirs.index.max()}
    if joined.empty:
        return {"days": 0, "median_abs_diff": float("nan"), "bad_share": float("nan"), "stale_ours": 0, **gaps}
    diff = (joined["a"] - joined["b"]).abs()
    stale = int(((joined["a"] == 0) & (joined["b"].abs() > 0.03)).sum())
    return {"days": len(joined), "median_abs_diff": float(diff.median()), "bad_share": float((diff > tolerance).mean()),
            "stale_ours": stale, **gaps}
