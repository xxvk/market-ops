"""Attention signal from Wikipedia pageviews. Hypothesis, fixed in advance: a surge in attention precedes a LARGER
move next session (volatility), not a particular direction, so the target is the absolute next-day return."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ingestion.wikipedia import views
from storage.base import Store
from validation.align import to_next_session
from validation.pipeline import Loader
from validation.walkforward import suggest_weight, summarize, walk_forward


def attention_signal(v: pd.Series, index: pd.DatetimeIndex, window: int = 28) -> pd.Series:
    """log views minus the mean of the previous `window` days; pageviews for day d are complete only on d+1."""
    lv = np.log1p(v)
    surprise = (lv - lv.shift(1).rolling(window).mean()).dropna()
    return to_next_session(surprise, index)


def run_wiki_validation(store: Store, entries: list, start: str, end: str, loader: Loader, train: int = 250, test: int = 60) -> list[dict]:
    rows = []
    for e in entries:
        v = views(store, e.wiki)
        if v.empty:
            continue
        px = loader(e.symbol, start, end)
        sig = attention_signal(v, px.index)
        tgt = px["Close"].pct_change().shift(-1).abs()
        summary = summarize(walk_forward(sig, tgt, train, test))
        rows.append({"signal": "wiki_attention", "source": "wikipedia", "ticker": e.symbol, **summary,
                     "suggested_prior": suggest_weight(summary), "directional": False, "note": "target is |next-day return|"})
    return rows
