"""Polymarket public data (free, no key): market discovery via Gamma, daily price history via CLOB.

History comes from the data API (the CLOB history endpoint was retired, HTTP 410, in late 2026): daily buckets, each
the price at 00:00 UTC of its date, the same alignment as the old data. Limit for that route: 200 requests per 10 s
(docs.polymarket.com/api-reference/rate-limits); this module makes about 3 a second."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

import pandas as pd

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache" / "polymarket"
SEARCH_URL = "https://gamma-api.polymarket.com/public-search"
HISTORY_URL = "https://data-api.polymarket.com/v2/prices-history"

Getter = Callable[[str, dict], dict]


def http_getter(min_interval: float = 0.3) -> Getter:
    import requests

    last = [0.0]

    def get(url: str, params: dict) -> dict:
        time.sleep(max(0.0, last[0] + min_interval - time.time()))
        last[0] = time.time()
        resp = requests.get(url, params=params, timeout=30, headers={"User-Agent": "market-ops"})
        resp.raise_for_status()
        return resp.json()

    return get


def _cached(path: Path, fetch: Callable[[], dict], refresh: bool = False) -> dict:
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    data = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return data


def search_markets(query: str, get: Getter, pages: int = 3, cache_dir: Path = CACHE_DIR, refresh: bool = False) -> pd.DataFrame:
    """One row per market with a usable YES token: question, token, dates, volume, closed."""
    rows = []
    for page in range(1, pages + 1):
        params = {"q": query, "limit_per_type": 20, "page": page, "keep_closed_markets": 1}
        data = _cached(cache_dir / f"search_{query.replace(' ', '_')}_{page}.json", lambda: get(SEARCH_URL, params), refresh)
        for event in data.get("events", []):
            for m in event.get("markets", []):
                tokens = json.loads(m["clobTokenIds"]) if m.get("clobTokenIds") else []
                if not tokens or not m.get("startDate"):
                    continue
                rows.append(
                    {
                        "question": m["question"],
                        "token": tokens[0],
                        "start": pd.Timestamp(m["startDate"]).tz_localize(None),
                        "end": pd.Timestamp(m["endDate"]).tz_localize(None) if m.get("endDate") else pd.NaT,
                        "volume": float(m.get("volume") or 0),
                        "closed": bool(m.get("closed")),
                    }
                )
        if not data.get("pagination", {}).get("hasMore"):
            break
    return pd.DataFrame(rows).drop_duplicates("token", ignore_index=True)


def price_history(token: str, get: Getter, cache_dir: Path = CACHE_DIR, refresh: bool = False) -> pd.Series:
    """Daily YES-token probability indexed by date."""
    path = cache_dir / f"hist_{token[:24]}.json"
    data = _cached(path, lambda: _all_pages(token, get), refresh)
    return daily_series(data)


def _all_pages(token: str, get: Getter) -> dict:
    params = {"token_id": token, "interval": "max", "bucketSeconds": 86400, "limit": 10000}
    rows, cursor = [], None
    while True:
        page = get(HISTORY_URL, {**params, "cursor": cursor} if cursor else params)
        rows += page.get("data", [])
        cursor = (page.get("pagination") or {}).get("next_cursor")
        if not cursor or not (page.get("pagination") or {}).get("has_more"):
            return {"data": rows}


def daily_series(payload: dict) -> pd.Series:
    """Accepts the data API shape and the old CLOB shape still in the cache. The API's last point is a snapshot of
    "now" (resolution 0); it is dropped so that every value means the same thing: the price at the start of its date."""
    if "history" in payload:
        points = [(h["t"], h["p"]) for h in payload["history"]]
    else:
        points = [(h["timestamp"], h["price"]) for h in payload.get("data", []) if h.get("resolution_seconds", 1)]
    if not points:
        return pd.Series(dtype=float)
    idx = pd.to_datetime([t for t, _ in points], unit="s").normalize()
    return pd.Series([p for _, p in points], index=idx).groupby(level=0).last()
