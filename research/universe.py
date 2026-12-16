"""The research universe (S&P 500 + Nasdaq-100) and the core tier that matters most.

- research universe: public member lists, used to find factors on a wide cross-section;
- core: your holdings (private/config/holdings.yaml); until that is filled, the US watchlist. Factor results are
  reported on the core names too, because they are what you care about. Membership never goes to the proposer.

Prices live in their own database under private/data (synced by iCloud, not committed; about 100 MB, a million rows).
Survivorship: today's members only. S&P names count from their listed 'date added'; companies that left an index
are still missing, so any result here is optimistic."""
from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Callable

import pandas as pd

from portfolio.holdings import load_positions
from storage.base import Store
from weighting.model import PRIVATE_DIR
from weighting.watchlist import Watchlist, market_of

DB_PATH, MEMBERS_PATH = PRIVATE_DIR / "data" / "universe.db", PRIVATE_DIR / "data" / "universe.json"
UA = "market-ops research (https://github.com/xxvk/market-ops)"
SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
NDX_URL = "https://api.nasdaq.com/api/quote/list-type/nasdaq100"
START = "2018-01-01"
Get = Callable[[str], str]


def http_get(url: str) -> str:
    import requests

    if "nasdaq" in url:  # its CDN stalls unfamiliar clients; this exact header pair is answered
        headers = {"User-Agent": "Mozilla/5.0 (Macintosh) market-ops research", "Accept": "application/json"}
    else:
        headers = {"User-Agent": UA}
    r = requests.get(url, timeout=60, headers=headers)
    r.raise_for_status()
    return r.text


def yahoo_symbol(symbol: str) -> str:
    return symbol.strip().replace(".", "-")  # BRK.B -> BRK-B


def members(get: Get = http_get) -> dict[str, dict]:
    """symbol -> {"indexes": [...], "added": 'YYYY-MM-DD' | None}."""
    out: dict[str, dict] = {}
    table = pd.read_html(io.StringIO(get(SP500_URL)), attrs={"id": "constituents"})[0]
    for row in table.to_dict("records"):
        added = pd.to_datetime(row.get("Date added"), errors="coerce")
        out[yahoo_symbol(row["Symbol"])] = {"indexes": ["sp500"], "added": None if pd.isna(added) else added.date().isoformat()}
    rows = json.loads(get(NDX_URL))["data"]["data"]["rows"]
    for row in rows:
        out.setdefault(yahoo_symbol(row["symbol"]), {"indexes": [], "added": None})["indexes"].append("ndx")
    if len(out) < 450 or len(rows) < 90:  # a changed page must not quietly shrink the universe
        raise ValueError(f"member lists look broken: {len(out)} names, {len(rows)} in the Nasdaq-100")
    return out


def core_symbols(wl: Watchlist, positions=None) -> tuple[list[str], str]:
    held = [p.symbol for p in (load_positions()[0] if positions is None else positions) if market_of(p.symbol) == "US"]
    if held:
        return sorted(held), "holdings"
    return sorted(e.symbol for e in wl.select("US") if e.instrument == "stock" and e.history != "new"), "watchlist (holdings are empty)"


def yahoo_batch(symbols: list[str], start: str, end: str) -> dict[str, pd.DataFrame]:
    import yfinance as yf

    data = yf.download(symbols, start=start, end=end, auto_adjust=True, group_by="ticker", threads=True, progress=False)
    return {s: data[s].dropna(subset=["Close"]) for s in symbols if s in data.columns.get_level_values(0)}


def update_prices(store: Store, names: list[str], end: str, download=yahoo_batch, batch: int = 100) -> list[str]:
    """Refetch the whole window (adjusted prices are rewritten). Returns the symbols that came back empty."""
    missing = []
    for i in range(0, len(names), batch):
        part = names[i:i + batch]
        frames = download(part, START, end)
        for symbol in part:
            df = frames.get(symbol)
            if df is None or df.empty:
                missing.append(symbol)
                continue
            rows = [(d.date().isoformat(), *(None if pd.isna(v) else float(v) for v in r))
                    for d, r in zip(df.index, df[["Open", "High", "Low", "Close", "Volume"]].itertuples(index=False))]
            store.add_daily(symbol, True, rows, START, end)
    return missing
