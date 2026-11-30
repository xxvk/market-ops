"""Historical daily data from free sources (yfinance), cached as CSV."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache"


def load_daily(symbol: str, start: str, end: str, cache_dir: Path = CACHE_DIR, adjust: bool = True) -> pd.DataFrame:
    """adjust=False keeps dividends unadjusted (splits are still adjusted by yfinance)."""
    path = cache_dir / f"{symbol.replace('^', '_')}_{start}_{end}{'' if adjust else '_raw'}.csv"
    if path.exists():
        return pd.read_csv(path, index_col=0, parse_dates=True)
    import yfinance as yf

    df = yf.Ticker(symbol).history(start=start, end=end, interval="1d", auto_adjust=adjust)
    if df.empty:
        raise ValueError(f"no data for {symbol} {start}..{end}")
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    df = df[["Open", "High", "Low", "Close", "Volume"]]
    cache_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(path)
    return df
