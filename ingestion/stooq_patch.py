"""Repair bad Hong Kong closes with Stooq, at READ time only: the database keeps what the vendor sent.

yfinance sometimes records a wrong close for an HK name, which puts a false return into an event window. Only HK symbols are
touched, only where Stooq has the same consecutive sessions, and never using Stooq's last bar (it may be taken before the close).
A bar is replaced under either rule:
  stale    our close equals our previous close while Stooq moved by more than 3 %;
  offset   the daily returns differ by more than 3 % on that day AND on the next, while the two-day returns agree within 1 %,
           i.e. our first close was wrong and the second one put it right (9888.HK 2022-03-14: ours +0.2 %, Stooq -17.8 %).
A disagreement that does not reverse is left alone: nothing says which source is right. The level is not copied: Stooq's return
is applied to our previous close, so a different adjustment base cannot leak in."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd

from ingestion import stooq

THRESHOLD = 0.03
AGREE = 0.01


@lru_cache(maxsize=4)
def _files(folder: Path) -> dict:
    return stooq.index(folder)


def bad_bars(ours: pd.DataFrame, theirs: pd.DataFrame) -> dict[pd.Timestamp, float]:
    """day -> factor that turns Stooq's prices of that day into replacements on our level."""
    out: dict[pd.Timestamp, float] = {}
    close, days = ours["Close"], ours.index

    def pair(k: int) -> tuple[float, float] | None:
        """(our return, Stooq's) for session k, when both have the same previous session and Stooq's bar is usable."""
        if k >= len(days) or days[k] not in theirs.index or days[k] >= theirs.index[-1]:
            return None
        i = theirs.index.get_loc(days[k])
        if i == 0 or theirs.index[i - 1] != days[k - 1] or not theirs["Close"].iat[i - 1] or not close.iat[k - 1]:
            return None
        return close.iat[k] / close.iat[k - 1] - 1, theirs["Close"].iat[i] / theirs["Close"].iat[i - 1] - 1

    for k in range(1, len(days)):
        first = pair(k)
        if first is None:
            continue
        a, b = first
        stale = a == 0 and abs(b) > THRESHOLD
        second = pair(k + 1) if abs(a - b) > THRESHOLD else None
        offset = bool(second) and abs(second[0] - second[1]) > THRESHOLD and \
            abs((1 + a) * (1 + second[0]) - (1 + b) * (1 + second[1])) < AGREE
        if stale or offset:
            out[days[k]] = float(close.iat[k - 1] * (1 + b) / theirs.at[days[k], "Close"])
    return out


def patch_bad_hk(symbol: str, df: pd.DataFrame, folder: Path | None = None) -> pd.DataFrame:
    """`df` with its bad HK bars replaced; unchanged when not HK or when there is no Stooq archive."""
    if not symbol.upper().endswith(".HK") or len(df) < 2:
        return df
    entry = stooq.lookup(_files(folder or stooq.FOLDER), symbol)
    if not entry:
        return df
    theirs = stooq.read(entry, df.index[0].date().isoformat())
    fixes = bad_bars(df, theirs)
    if not fixes:
        return df
    df = df.copy()
    for day, factor in fixes.items():
        for col in ("Open", "High", "Low", "Close"):
            df.at[day, col] = theirs.at[day, col] * factor
        df.at[day, "Volume"] = theirs.at[day, "Volume"]
    return df
