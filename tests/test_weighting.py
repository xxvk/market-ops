from datetime import datetime, timedelta

from aggregation.score import aggregate
from weighting.model import Signal, WeightTable, corroboration_boost, recency_decay, signal_weight

NOW = datetime(2026, 11, 30, 15, 0)


def test_ticker_sensitivity_differs_by_domain():
    t = WeightTable.load()
    sig = Signal("finnhub_news", "memory_storage", "MU", NOW, 1.0)
    sig_aapl = Signal("finnhub_news", "memory_storage", "AAPL", NOW, 1.0)
    assert signal_weight(t, sig, NOW) > signal_weight(t, sig_aapl, NOW)


def test_recency_halves_at_half_life():
    assert abs(recency_decay(1800) - 0.5) < 1e-9


def test_corroboration_capped():
    assert corroboration_boost(1) == 1.0
    assert corroboration_boost(10) == 1.5


def test_aggregate_weights_filing_over_social():
    t = WeightTable.load()
    sigs = [
        Signal("sec_edgar", "memory_storage", "MU", NOW - timedelta(minutes=1), 1.0, "e1"),
        Signal("reddit", "memory_storage", "MU", NOW - timedelta(minutes=1), -1.0, "e2"),
    ]
    out = aggregate(t, sigs, "MU", NOW)
    assert out["prediction"] > 0
