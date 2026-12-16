"""Write Polymarket markets and daily price history into the Store.

Reads go through the same on-disk cache as validation, so a first sync of already-downloaded
data works offline. With refresh=True, search pages and open-market histories are refetched
(closed markets are final and never refetched)."""
from __future__ import annotations

import pandas as pd
import yaml

from ingestion.polymarket import CACHE_DIR, Getter, price_history, search_markets
from storage.base import Store
from weighting.model import config_path


def sync_query(store: Store, query: str, get: Getter, cache_dir=CACHE_DIR, refresh: bool = False) -> tuple[int, int]:
    """Sync every market matching one search query. Returns (markets, price_points)."""
    markets = search_markets(query, get, cache_dir=cache_dir, refresh=refresh)
    points, gone, refetched = 0, 0, 0
    for m in markets.to_dict("records"):
        live = refresh and not m["closed"]
        try:
            series = price_history(m["token"], get, cache_dir, refresh=refresh and not m["closed"])
        except Exception:  # a delisted market answers 410: keep what the database already has, carry on
            gone += 1
            refetched += live
            continue
        refetched += live
        prices = [(ts.date().isoformat(), float(p)) for ts, p in series.items()]
        store.add_pm_market(
            {
                "token": m["token"], "question": m["question"], "query": query,
                "start": m["start"].date().isoformat(),
                "end": None if pd.isna(m["end"]) else m["end"].date().isoformat(),
                "volume": m["volume"], "closed": m["closed"],
            },
            prices,
        )
        points += len(prices)
    if gone and refetched and gone >= refetched:  # not one delisted market: the price endpoint itself is refusing
        raise RuntimeError(f"price history refused for every open market of {query!r} (HTTP 410?); the endpoint may have moved")
    if gone:
        print(f"{query}: {gone} markets could not be fetched (delisted or blocked); stored history is kept")
    return len(markets), points


def configured_queries(path=None) -> list[str]:
    cfg = yaml.safe_load((path or config_path("polymarket.yaml")).read_text())["signals"]
    return sorted({c["query"] for c in cfg.values()})


def sync_all(store: Store, get: Getter, queries: list[str] | None = None, refresh: bool = False, cache_dir=CACHE_DIR) -> dict:
    result = {}
    for q in queries or configured_queries():
        result[q] = sync_query(store, q, get, cache_dir, refresh)
    return result
