"""Pre-market / after-hours features from stored 1m bars (US sessions, New York time).

Yahoo keeps ~30 days of 1m data, so there is no history to backtest. The plan: `collect` copies the bars
every week or two, this module turns them into daily features, and walk-forward IC runs once roughly a year
of days has piled up. Until then `coverage` reports how far along it is."""
from __future__ import annotations

import pandas as pd

from storage.base import Store

NY = "America/New_York"
OPEN, CLOSE = 9 * 60 + 30, 16 * 60
NEEDED_DAYS = 310  # 250 train + 60 test


def to_frame(rows: list[tuple]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
    df.index = pd.to_datetime(df.pop("ts")).dt.tz_convert(NY)
    return df


def daily_extended(rows: list[tuple]) -> pd.DataFrame:
    """One row per New York date: pre_ret (last pre-market price vs previous regular close), post_ret (last
    after-hours price vs that day's regular close), reg_open, reg_close and the intraday target reg_close/reg_open-1."""
    df = to_frame(rows)
    if df.empty:
        return pd.DataFrame()
    mins = df.index.hour * 60 + df.index.minute
    day = df.index.normalize().tz_localize(None)
    reg = df[(mins >= OPEN) & (mins < CLOSE) & (df["volume"] > 0)]
    rday = reg.index.normalize().tz_localize(None)
    out = pd.DataFrame({"reg_open": reg["open"].groupby(rday).first(), "reg_close": reg["close"].groupby(rday).last()})
    # Yahoo reports 0 volume for extended-hours bars, so these use price only; the regular session still needs volume > 0
    # (an IPO's zero-volume indicative quotes before the first trade are not an opening price).
    pre = df[mins < OPEN]["close"].groupby(day[mins < OPEN]).last()
    post = df[mins >= CLOSE]["close"].groupby(day[mins >= CLOSE]).last()
    out["pre_ret"] = pre.reindex(out.index) / out["reg_close"].shift(1) - 1
    out["post_ret"] = post.reindex(out.index) / out["reg_close"] - 1
    out["intraday"] = out["reg_close"] / out["reg_open"] - 1
    return out


def coverage(store: Store, symbols: list[str]) -> str:
    have = {}
    for s in symbols:
        rows = store.bars(s, "1m")
        if rows:
            d = daily_extended(rows)
            have[s] = int(d["pre_ret"].notna().sum() + 0) if not d.empty else 0
    if not have:
        return f"no data yet: run `collect --all-watchlist --market US` every week or two (need ~{NEEDED_DAYS} days per symbol)"
    best = max(have.values())
    return (f"accumulating, not testable yet: {len(have)}/{len(symbols)} US symbols have 1m bars, best has {best} days with a "
            f"pre-market print (need ~{NEEDED_DAYS})")
