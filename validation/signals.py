"""Historical (signal, target) builders. Each signal is known before its target window starts."""
from __future__ import annotations

import pandas as pd


def gap_signal(px: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Overnight gap (open vs prior close) vs same-day open-to-close return."""
    sig = px["Open"] / px["Close"].shift(1) - 1.0
    tgt = px["Close"] / px["Open"] - 1.0
    return sig.dropna(), tgt


def vix_signal(vix: pd.DataFrame, px: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Falling VIX is bullish: -dVIX (day t close) vs next-day close-to-close return."""
    sig = -vix["Close"].pct_change()
    tgt = px["Close"].pct_change().shift(-1)
    return sig.dropna(), tgt


def vix_oc_signal(vix: pd.DataFrame, px: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """-dVIX (US day t close) vs next day's open-to-close return: the part you can still trade.

    For markets that close before the US does (JP/CN/HK), US news arrives after their close of day t,
    so the close(t)->close(t+1) return in `vix_signal` already contains the overnight gap that reacts to it."""
    sig = -vix["Close"].pct_change()
    tgt = (px["Close"] / px["Open"] - 1.0).shift(-1)
    return sig.dropna(), tgt


BUILDERS = {"gap": "yfinance_price", "vix": "cboe_vix", "vix_oc": "cboe_vix"}
