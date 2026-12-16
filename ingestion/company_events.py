"""Company events that move a holding: earnings dates and surprises (yfinance, years of history and the next date)
and insider transactions (Nasdaq's public endpoint, about two years). Neither needs a key or a contact address."""
from __future__ import annotations

import json
from typing import Callable

import pandas as pd

from storage.base import Store

NASDAQ = "https://api.nasdaq.com/api/company/{symbol}/insider-trades?limit=1000"
Get = Callable[[str], str]
Earnings = Callable[[str], pd.DataFrame]


def yahoo_earnings(symbol: str) -> pd.DataFrame:
    import yfinance as yf

    return yf.Ticker(symbol).get_earnings_dates(limit=100)


def _num(text) -> float | None:
    s = str(text or "").replace("$", "").replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def sync_earnings(store: Store, symbol: str, fetch: Earnings = yahoo_earnings) -> int:
    df = fetch(symbol)
    if df is None or df.empty:
        return 0
    clean = lambda v: None if pd.isna(v) else float(v)
    rows = [(symbol, ts.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"), clean(r.get("EPS Estimate")),
             clean(r.get("Reported EPS")), clean(r.get("Surprise(%)"))) for ts, r in df.iterrows()]
    return store.add_earnings(rows)


def sync_insiders(store: Store, symbol: str, get: Get) -> int:
    data = json.loads(get(NASDAQ.format(symbol=symbol.replace("-", "."))))
    table = ((data.get("data") or {}).get("transactionTable") or {}).get("table") or {}
    rows = []
    for r in table.get("rows") or []:
        date, shares = pd.to_datetime(r.get("lastDate"), format="%m/%d/%Y", errors="coerce"), _num(r.get("sharesTraded"))
        if pd.isna(date) or shares is None or not r.get("insider"):
            continue
        rows.append((symbol, date.date().isoformat(), r["insider"], r.get("relation"), r.get("transactionType") or "",
                     r.get("ownType") or "", shares, _num(r.get("lastPrice")), _num(r.get("sharesHeld"))))
    return store.add_insider_trades(rows)
