"""Lookahead audit: a signal at date T must not change when data after T is removed.

Targets are allowed (required) to look forward; only the signal side is checked."""
import numpy as np
import pandas as pd
import pytest

from validation.news_pipeline import news_signals
from validation.polymarket_pipeline import probability_signal
from validation.signals import gap_signal, vix_oc_signal, vix_signal


def _px(n=400, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2022-01-03", periods=n)
    close = 100 * np.cumprod(1 + rng.normal(0, 0.01, n))
    open_ = close * (1 + rng.normal(0, 0.004, n))
    return pd.DataFrame({"Open": open_, "High": close * 1.01, "Low": close * 0.99, "Close": close, "Volume": 1000}, index=idx)


def assert_causal(build, cut_at=250):
    """build(cutoff_position | None) -> signal Series. Signal values up to the cut must be identical."""
    full, cut = build(None), build(cut_at)
    grid = pd.bdate_range("2022-01-03", periods=cut_at)  # compare on the whole kept window, NaN included,
    pd.testing.assert_series_equal(full.reindex(grid), cut.reindex(grid), check_names=False)  # so a signal that
    # needs tomorrow's data (NaN once tomorrow is cut) is caught on the last kept day


def test_gap_vix_and_vix_oc_signals_are_causal():
    px, vix = _px(seed=1), _px(seed=2)
    for fn, picks_vix in ((gap_signal, False), (vix_signal, True), (vix_oc_signal, True)):
        def build(cut, fn=fn, picks_vix=picks_vix):
            p, v = (px, vix) if cut is None else (px.iloc[:cut], vix.iloc[:cut])
            return (fn(v, p) if picks_vix else fn(p))[0]
        assert_causal(build)


def test_news_signals_are_causal():
    px = _px(seed=3)
    rng = np.random.default_rng(4)
    news = pd.DataFrame({"tone": rng.normal(0, 1, len(px)), "volume": rng.uniform(1, 2, len(px))}, index=px.index)

    for name in ("news_tone", "news_tone_x_volume"):
        def build(cut, name=name):
            p = px if cut is None else px.iloc[:cut]
            return news_signals(news, p)[name][0]
        assert_causal(build)


def test_polymarket_signal_is_causal():
    idx = pd.bdate_range("2022-01-03", periods=300)
    rng = np.random.default_rng(5)
    hist = {f"t{i}": pd.Series(np.clip(0.5 + np.cumsum(rng.normal(0, 0.01, 300)), 0, 1), index=idx) for i in range(3)}
    vols = {k: 1e6 for k in hist}

    def build(cut):
        h = hist if cut is None else {k: v.iloc[:cut] for k, v in hist.items()}
        return probability_signal(h, vols, 10_000)
    assert_causal(build)


def test_targets_look_forward_by_design_and_vix_oc_is_next_day_open_to_close():
    px, vix = _px(seed=6), _px(seed=7)
    _, tgt = vix_oc_signal(vix, px)
    t = px.index[100]
    assert tgt[t] == pytest.approx(px["Close"].iloc[101] / px["Open"].iloc[101] - 1)
    _, tgt_cc = vix_signal(vix, px)
    assert tgt_cc[t] == pytest.approx(px["Close"].iloc[101] / px["Close"].iloc[100] - 1)


def test_checker_catches_a_lookahead_signal():
    px = _px(seed=8)

    def peeking(cut):  # uses tomorrow's close: must fail
        p = px if cut is None else px.iloc[:cut]
        return (p["Close"].shift(-1) / p["Close"] - 1).dropna()
    with pytest.raises(AssertionError):
        assert_causal(peeking)
