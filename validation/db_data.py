"""Daily prices through the database: fetched once, then served from SQLite on any machine that has the db."""
from __future__ import annotations

import pandas as pd

from ingestion.stooq_patch import patch_bad_hk
from storage.base import Store
from validation.data import load_daily
from validation.pipeline import Loader


def db_loader(store: Store, adjust: bool = True, fetch: Loader | None = None) -> Loader:
    """Loader(symbol, start, end): serve a covered window from the db, otherwise fetch, store, and serve.

    `fetch` defaults to yfinance with the CSV cache; an empty or failed fetch raises ValueError as load_daily does.
    Bad Hong Kong closes are repaired from the Stooq archives on the way out (ingestion/stooq_patch.py)."""
    fetch = fetch or (lambda s, a, b: load_daily(s, a, b, adjust=adjust))

    def load(symbol: str, start: str, end: str) -> pd.DataFrame:
        if not store.daily_covered(symbol, adjust, start, end):
            df = fetch(symbol, start, end)
            rows = [(d.date().isoformat(), *(None if pd.isna(v) else float(v) for v in r))
                    for d, r in zip(df.index, df[["Open", "High", "Low", "Close", "Volume"]].itertuples(index=False))]
            store.add_daily(symbol, adjust, rows, start, end)
        rows = store.daily(symbol, adjust, start, end)
        if not rows:
            raise ValueError(f"no data for {symbol} {start}..{end}")
        df = pd.DataFrame(rows, columns=["date", "Open", "High", "Low", "Close", "Volume"])
        df.index = pd.to_datetime(df.pop("date"))
        return patch_bad_hk(symbol, df)
    return load
