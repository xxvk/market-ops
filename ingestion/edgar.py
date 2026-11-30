"""SEC EDGAR 8-K history (free, official). SEC requires a declared User-Agent with contact info."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Callable

import pandas as pd

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache" / "edgar"
TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
OLDER_URL = "https://data.sec.gov/submissions/{name}"

Fetcher = Callable[[str], dict]


def http_fetcher(cache_dir: Path = CACHE_DIR, min_interval: float = 0.15) -> Fetcher:
    ua = os.environ.get("MARKET_OPS_SEC_UA", "").strip()
    if not ua:
        raise RuntimeError(
            "Set MARKET_OPS_SEC_UA to 'Your Name your@email' (SEC fair-access policy requires it)."
        )
    import requests

    cache_dir.mkdir(parents=True, exist_ok=True)

    def fetch(url: str) -> dict:
        path = cache_dir / (url.split("//", 1)[1].replace("/", "_"))
        if path.exists():
            return json.loads(path.read_text())
        time.sleep(min_interval)
        resp = requests.get(url, headers={"User-Agent": ua}, timeout=30)
        resp.raise_for_status()
        path.write_text(resp.text)
        return resp.json()

    return fetch


def get_cik(ticker: str, fetch: Fetcher) -> int:
    for row in fetch(TICKER_MAP_URL).values():
        if row["ticker"].upper() == ticker.upper():
            return int(row["cik_str"])
    raise KeyError(f"{ticker} not found in SEC ticker map")


def _rows(block: dict) -> pd.DataFrame:
    return pd.DataFrame(
        {"form": block["form"], "filing_date": block["filingDate"], "items": block["items"]}
    )


def list_8k(ticker: str, fetch: Fetcher, start: str = "2018-01-01") -> pd.DataFrame:
    """Return one row per 8-K: filing_date (datetime) and items (list of item codes)."""
    sub = fetch(SUBMISSIONS_URL.format(cik=get_cik(ticker, fetch)))
    frames = [_rows(sub["filings"]["recent"])]
    for f in sub["filings"].get("files", []):
        if f["filingTo"] >= start:
            frames.append(_rows(fetch(OLDER_URL.format(name=f["name"]))))
    df = pd.concat(frames, ignore_index=True)
    df = df[df["form"] == "8-K"].copy()
    df["filing_date"] = pd.to_datetime(df["filing_date"])
    df = df[df["filing_date"] >= start]
    df["items"] = df["items"].map(lambda s: [i for i in str(s).split(",") if i])
    return df[["filing_date", "items"]].reset_index(drop=True)
