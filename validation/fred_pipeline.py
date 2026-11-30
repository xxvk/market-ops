"""Walk-forward IC of daily FRED changes vs next-day returns of US watchlist stocks."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml

from ingestion.fred import CACHE_DIR, Getter, series
from validation.data import load_daily
from validation.pipeline import Loader
from validation.walkforward import suggest_weight, summarize, walk_forward
from weighting.model import config_path


def fred_signal(obs: pd.Series, px_index: pd.DatetimeIndex, direction: int, lag_days: int = 1) -> pd.Series:
    """direction * change of the series, placed on the trading day `lag_days` after the observation date.

    FRED posts a day's value after the fact, so a change dated d is not usable on d."""
    ds = (obs.diff().dropna()) * direction
    pos = px_index.searchsorted(ds.index, side="right") + (lag_days - 1)
    keep = pos < len(px_index)
    out = pd.Series(ds.values[keep], index=px_index[pos[keep]])
    return out[~out.index.duplicated(keep="last")]


def run_fred_validation(get: Getter, start: str, end: str, tickers: list[str], loader: Loader = load_daily,
                        config: Path | None = None, cache_dir: Path = CACHE_DIR, store=None,
                        train: int = 250, test: int = 60) -> list[dict]:
    results = []
    cfg = yaml.safe_load((config or config_path("fred.yaml")).read_text())["signals"]
    for name, c in cfg.items():
        obs = series(c["series"], get, cache_dir, store=store)
        for ticker in tickers:
            px = loader(ticker, start, end)
            sig = fred_signal(obs, px.index, c["direction"])
            tgt = px["Close"].pct_change().shift(-1)
            summary = summarize(walk_forward(sig, tgt, train, test))
            results.append({"signal": f"fred_{name}", "source": "fred", "ticker": ticker, **summary,
                            "suggested_prior": suggest_weight(summary)})
    return results
