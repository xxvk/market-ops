"""Per-ticker 8-K reaction study using free EDGAR + yfinance history."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ingestion.edgar import Fetcher, list_8k
from validation.data import load_daily
from validation.event_study import abnormal_2day, event_days, reaction_stats
from validation.pipeline import REPORT_DIR, Loader
from weighting.watchlist import benchmark_for, load_watchlist


def run_edgar_study(
    tickers: list[str],
    start: str,
    end: str,
    fetch: Fetcher,
    loader: Loader = load_daily,
    benchmark: str | None = None,
    min_n: int = 20,
    store=None,
) -> pd.DataFrame:
    """benchmark=None: each ticker is adjusted by its own market's index (SPY, ^N225, 510300.SS, ^HSI)."""
    markets = load_watchlist().markets
    benches: dict[str, pd.DataFrame] = {}
    frames = []
    for ticker in tickers:
        sym = benchmark or benchmark_for(ticker, markets)
        if sym not in benches:
            benches[sym] = loader(sym, start, end)
        bench = benches[sym]
        try:
            px = loader(ticker, start, end)
            filings = list_8k(ticker, fetch, start)
        except Exception as e:  # not in SEC's ticker map, no price data, or a refused request: skip that one
            print(f"edgar: {ticker} skipped ({type(e).__name__}: {str(e)[:80]})")
            continue
        filings = filings[filings["filing_date"] <= pd.Timestamp(end)]
        if store is not None:  # archival copy so the filing list survives a cache clean or a new machine
            store.add_filings(ticker, [(d.date().isoformat(), "8-K", i) for d, items in zip(filings["filing_date"], filings["items"])
                                       for i in (items or ["none"])])
        stats = reaction_stats(abnormal_2day(px, bench), event_days(filings, px.index), min_n)
        stats.insert(0, "ticker", ticker)
        stats.insert(1, "benchmark", sym)
        frames.append(stats)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def save_edgar_report(df: pd.DataFrame, start: str, end: str, report_dir: Path = REPORT_DIR) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"edgar_{start}_{end}.json"
    path.write_text(json.dumps(df.to_dict("records"), indent=2, default=float))
    return path
