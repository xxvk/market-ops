"""GDELT DOC 2.0 daily news tone/volume per company (free, no key, 2017+ in timeline modes).

GDELT asks for at most one request per 5 seconds; we space requests, back off, and cache."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

import pandas as pd

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache" / "gdelt"
URL = "https://api.gdeltproject.org/api/v2/doc/doc"

Getter = Callable[[dict], str]


def http_getter(min_interval: float = 6.0, retries: int = 4) -> Getter:
    import requests

    last = [0.0]

    def get(params: dict) -> str:
        for attempt in range(retries):
            time.sleep(max(0.0, last[0] + min_interval * (attempt + 1) - time.time()))
            last[0] = time.time()
            text = requests.get(URL, params=params, timeout=60).text
            if not text.startswith("Please limit requests"):
                return text
        raise RuntimeError("GDELT keeps rate-limiting this IP; retry later")

    return get


def _series(text: str) -> pd.Series:
    data = json.loads(text)["timeline"][0]["data"]
    idx = pd.to_datetime([d["date"] for d in data], format="%Y%m%dT%H%M%SZ").normalize()
    return pd.Series([d["value"] for d in data], index=idx)


def daily_news(query: str, start: str, end: str, get: Getter, cache_dir: Path = CACHE_DIR) -> pd.DataFrame:
    """Columns: tone (mean article tone, + positive), volume (share of global coverage)."""
    cols = {}
    for mode, name in (("timelinetone", "tone"), ("timelinevol", "volume")):
        path = cache_dir / f"{query.replace(' ', '_')}_{mode}_{start}_{end}.json"
        if path.exists():
            text = path.read_text()
        else:
            text = get(
                {
                    "query": f'"{query}" sourcelang:eng',
                    "mode": mode,
                    "startdatetime": pd.Timestamp(start).strftime("%Y%m%d000000"),
                    "enddatetime": pd.Timestamp(end).strftime("%Y%m%d000000"),
                    "format": "json",
                }
            )
            cache_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        cols[name] = _series(text)
    return pd.DataFrame(cols)
