"""Market-wide index signals (VIX term structure, VVIX, SKEW) as extra walk-forward signals per ticker."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import pandas as pd
import yaml

from weighting.model import config_path

Loader = Callable[[str, str, str], pd.DataFrame]  # same shape as validation.pipeline.Loader (not imported: circular)


def load_defs(path: Path | None = None) -> dict:
    return yaml.safe_load((path or config_path("market_signals.yaml")).read_text())["signals"]


def build_series(defs: dict, loader: Loader, start: str, end: str) -> dict[str, tuple[pd.Series, int]]:
    """name -> (daily series, direction). A ratio when `den` is given, else the level of `num`."""
    out = {}
    for name, d in defs.items():
        num = loader(d["num"], start, end)["Close"]
        series = num / loader(d["den"], start, end)["Close"].reindex(num.index) if d.get("den") else num
        out[name] = (series.dropna(), d["direction"])
    return out


def market_signal(series: pd.Series, direction: int, px: pd.DataFrame, open_to_close: bool) -> tuple[pd.Series, pd.Series]:
    """direction * one-day change of the index series vs the next day's return.

    open_to_close=True for markets that close before the US does: the US move arrives after their close, so only
    the next session's open-to-close part is still tradable (same reasoning as vix_oc)."""
    sig = (direction * series.pct_change()).dropna()
    tgt = (px["Close"] / px["Open"] - 1.0).shift(-1) if open_to_close else px["Close"].pct_change().shift(-1)
    return sig, tgt
