"""FRED macro series via the public fredgraph CSV (free, no API key). Cached on disk and archived in the db."""
from __future__ import annotations

import io
import time
from pathlib import Path
from typing import Callable

import pandas as pd

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache" / "fred"
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
# FRED stalls requests whose User-Agent is a bare tool name (read timeouts); a browser-style string works.
UA = "Mozilla/5.0 (Macintosh) market-ops research"

Getter = Callable[[str, dict], str]


def http_getter(min_interval: float = 0.6, retries: int = 4) -> Getter:
    import requests

    last = [0.0]

    def get(url: str, params: dict) -> str:
        for attempt in range(retries):
            time.sleep(max(0.0, last[0] + min_interval - time.time()))
            last[0] = time.time()
            try:
                r = requests.get(url, params=params, timeout=30, headers={"User-Agent": UA})
                r.raise_for_status()
                return r.text
            except requests.RequestException:
                if attempt == retries - 1:
                    raise
                time.sleep(2 ** attempt)
        raise RuntimeError("unreachable")

    return get


def series(series_id: str, get: Getter, cache_dir: Path | None = None, refresh: bool = False, store=None,
           since: str = "2015-01-01") -> pd.Series:
    """Daily observations indexed by observation date; FRED's missing days ('.' or blank) are dropped."""
    cache_dir = cache_dir or CACHE_DIR  # resolved at call time, so tests can redirect it
    path = cache_dir / f"{series_id}.csv"
    if path.exists() and not refresh:
        text = path.read_text()
    else:
        text = get(URL, {"id": series_id, "cosd": since})  # start date keeps the download small
        cache_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    df = pd.read_csv(io.StringIO(text), na_values=["."])
    out = pd.Series(df.iloc[:, 1].values, index=pd.to_datetime(df.iloc[:, 0]), name=series_id).dropna().astype(float)
    if store is not None:
        store.add_macro(series_id, [(d.date().isoformat(), float(v)) for d, v in out.items()])
    return out
