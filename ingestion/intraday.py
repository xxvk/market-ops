"""Intraday bars from yfinance into the database. Yahoo keeps only ~30 days of 1m data (7 days per request),
so collection must be repeated: whatever is not copied here is lost. Pre/post-market bars are kept
(that is where an IPO's price discovery happens)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable

import pandas as pd

from storage.base import Store

# 1m: 7 days per request, ~30 days back. Coarser intervals reach further back; see Yahoo's limits.
MAX_SPAN = {"1m": 7, "2m": 59, "5m": 59, "15m": 59, "30m": 59, "60m": 700}
MAX_BACK = {"1m": 29, "2m": 59, "5m": 59, "15m": 59, "30m": 59, "60m": 700}

History = Callable[[str, str, str, str], pd.DataFrame]


def yahoo_history(symbol: str, start: str, end: str, interval: str) -> pd.DataFrame:
    import yfinance as yf

    return yf.Ticker(symbol).history(start=start, end=end, interval=interval, prepost=True, auto_adjust=False)


def _rows(df: pd.DataFrame) -> list[tuple]:
    if df.empty:
        return []
    idx = df.index.tz_convert("UTC") if df.index.tz is not None else df.index.tz_localize("UTC")
    out = []
    for ts, r in zip(idx, df[["Open", "High", "Low", "Close", "Volume"]].itertuples(index=False)):
        if pd.isna(r.Close):
            continue
        out.append((ts.strftime("%Y-%m-%dT%H:%M:%SZ"), *(None if pd.isna(v) else float(v) for v in r)))
    return out


def collect(store: Store, symbol: str, interval: str = "1m", listing: str | None = None,
            history: History = yahoo_history, today: datetime | None = None) -> dict:
    """Fetch what Yahoo still has and not yet stored, in request-sized chunks. Safe to re-run."""
    today = today or datetime.now(timezone.utc)
    floor = (today - timedelta(days=MAX_BACK[interval])).date()
    lo, hi, _ = store.bar_range(symbol, interval)
    start = max(floor, pd.Timestamp(listing).date() if listing else floor)
    if hi:  # resume from the last stored day (that day is re-fetched in case it was partial)
        start = max(start, pd.Timestamp(hi).date())
    end = (today + timedelta(days=1)).date()
    added = got = 0
    cur = start
    while cur < end:
        nxt = min(cur + timedelta(days=MAX_SPAN[interval]), end)
        rows = _rows(history(symbol, cur.isoformat(), nxt.isoformat(), interval))
        got += len(rows)
        added += store.add_bars(symbol, interval, rows)
        cur = nxt
    first, last, total = store.bar_range(symbol, interval)
    missed = bool(listing) and pd.Timestamp(listing).date() < floor and not lo
    return {"symbol": symbol, "interval": interval, "fetched": got, "added": added, "total": total,
            "first": first, "last": last, "listing_beyond_yahoo_window": missed}
