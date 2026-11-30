"""Descriptive price profile for symbols too young for walk-forward IC: every day of data counts."""
from __future__ import annotations

import math

import pandas as pd


def price_profile(px: pd.DataFrame) -> dict:
    """Total return, realised vol, max drawdown, day-1 and extreme-day moves. Needs >= 1 bar."""
    close = px["Close"]
    ret = close.pct_change().dropna()
    first = px.iloc[0]
    out = {
        "bars": len(px),
        "first_date": px.index[0].date().isoformat(),
        "last_date": px.index[-1].date().isoformat(),
        "day1_intraday": float(first["Close"] / first["Open"] - 1),
        "day1_range": float(first["High"] / first["Low"] - 1),
        "total_return": float(close.iloc[-1] / first["Open"] - 1),  # from the first print, not the first close
        "max_drawdown": float((close / close.cummax() - 1).min()),
    }
    if len(ret) >= 2:
        out["ann_vol"] = float(ret.std(ddof=1) * math.sqrt(252))
        out["best_day"], out["worst_day"] = float(ret.max()), float(ret.min())
    return out
