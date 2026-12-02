"""Place a daily series on the trading session it becomes usable."""
from __future__ import annotations

import pandas as pd


def to_next_session(series: pd.Series, index: pd.DatetimeIndex, lag: int = 1) -> pd.Series:
    """Value dated d lands on the lag-th session strictly after d (lag=1: next session). Later duplicates win."""
    pos = index.searchsorted(series.index, side="right") + (lag - 1)
    keep = pos < len(index)
    out = pd.Series(series.values[keep], index=index[pos[keep]])
    return out[~out.index.duplicated(keep="last")]
