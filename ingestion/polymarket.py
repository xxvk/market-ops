"""Polymarket public data (free, no key): market discovery via Gamma, daily price history via CLOB.

Resolved markets only return history with coarse fidelity (daily) and interval=max; fine
fidelity needs windows of ~14 days or less, so this module sticks to daily."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

import pandas as pd

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache" / "polymarket"
SEARCH_URL = "https://gamma-api.polymarket.com/public-search"
HISTORY_URL = "https://clob.polymarket.com/prices-history"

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
    data = _cached(
        cache_dir / f"hist_{token[:24]}.json",
        lambda: get(HISTORY_URL, {"market": token, "interval": "max", "fidelity": 1440}),
        refresh,
    )
    hist = data.get("history", [])
    if not hist:
        return pd.Series(dtype=float)
    idx = pd.to_datetime([h["t"] for h in hist], unit="s").normalize()
    return pd.Series([h["p"] for h in hist], index=idx).groupby(level=0).last()
