"""Signal validity check: rank IC between weighted signal and forward return (0.1 stage, pre-Qlib)."""
from __future__ import annotations

import pandas as pd


def rank_ic(signal: pd.Series, forward_return: pd.Series) -> float:
    joined = pd.concat([signal, forward_return], axis=1, keys=["s", "r"], sort=True).dropna()
    if len(joined) < 3:
        return float("nan")
    return joined["s"].rank().corr(joined["r"].rank())


def forward_returns(close: pd.Series, horizon: int = 5) -> pd.Series:
    return close.shift(-horizon) / close - 1.0
