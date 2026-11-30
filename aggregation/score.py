"""Aggregate weighted signals for one ticker into a prediction score in [-1, 1]."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from weighting.model import Signal, WeightTable, signal_weight


def aggregate(table: WeightTable, signals: list[Signal], ticker: str, now: datetime) -> dict:
    relevant = [s for s in signals if s.ticker == ticker]
    sources_by_event: dict[str, set] = defaultdict(set)
    for s in relevant:
        if s.event_id:
            sources_by_event[s.event_id].add(s.source)

    contributions = []
    for s in relevant:
        n = len(sources_by_event[s.event_id]) if s.event_id else 1
        w = signal_weight(table, s, now, distinct_sources=n)
        contributions.append({"source": s.source, "domain": s.domain, "weight": w, "score": s.score})

    total_w = sum(c["weight"] for c in contributions)
    prediction = sum(c["weight"] * c["score"] for c in contributions) / total_w if total_w else 0.0
    return {"ticker": ticker, "prediction": prediction, "total_weight": total_w, "contributions": contributions}
