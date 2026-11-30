"""Free price source via yfinance, including pre/post-market bars. Unofficial; may be throttled."""
from __future__ import annotations

import pandas as pd


def fetch_bars(ticker: str, period: str = "5d", interval: str = "1m") -> pd.DataFrame:
    import yfinance as yf

    df = yf.Ticker(ticker).history(period=period, interval=interval, prepost=True)
    return df[["Open", "High", "Low", "Close", "Volume"]] if not df.empty else df


def extended_hours_signal(df: pd.DataFrame) -> float:
    """Directional score in [-1, 1] from the latest bar vs the previous regular-session close."""
    if df.empty:
        return 0.0
    idx = df.index.tz_convert("America/New_York")
    regular = df[(idx.hour * 60 + idx.minute >= 570) & (idx.hour * 60 + idx.minute < 960)]
    if regular.empty:
        return 0.0
    ref = regular["Close"].iloc[-1]
    last = df["Close"].iloc[-1]
    return max(-1.0, min(1.0, (last - ref) / ref * 20))
