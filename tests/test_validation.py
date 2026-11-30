import numpy as np
import pandas as pd

from validation.pipeline import run_validation
from validation.walkforward import suggest_weight, summarize, walk_forward


def _px(n=900, seed=0, informative=True):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2020-01-01", periods=n)
    gap = rng.normal(0, 0.01, n)
    intraday = (0.5 * gap if informative else 0) + rng.normal(0, 0.01, n)
    close = 100 * np.cumprod(1 + gap * 0 + intraday)
    open_ = np.empty(n)
    open_[0] = 100
    open_[1:] = close[:-1] * (1 + gap[1:])
    close = open_ * (1 + intraday)
    return pd.DataFrame({"Open": open_, "High": close, "Low": open_, "Close": close, "Volume": 1}, index=idx)


def test_informative_signal_gets_positive_prior():
    px = _px(informative=True)
    sig = px["Open"] / px["Close"].shift(1) - 1
    tgt = px["Close"] / px["Open"] - 1
    summary = summarize(walk_forward(sig.dropna(), tgt))
    assert summary["oos_ic"] > 0.2
    assert suggest_weight(summary) > 0


def test_noise_signal_gets_zero_prior():
    px = _px(informative=False, seed=1)
    sig = px["Open"] / px["Close"].shift(1) - 1
    tgt = px["Close"] / px["Open"] - 1
    assert suggest_weight(summarize(walk_forward(sig.dropna(), tgt))) == 0.0


def test_pipeline_with_injected_loader():
    data = {"^VIX": _px(seed=2), "FAKE": _px(seed=3)}
    res = run_validation(["FAKE"], "2020-01-01", "2023-06-01", loader=lambda s, a, b: data[s])
    assert {r["signal"] for r in res} == {"gap", "vix", "vix_oc"}
    gap = next(r for r in res if r["signal"] == "gap")
    assert gap["suggested_prior"] > 0


def test_rank_ic_matches_independent_spearman_with_ties():
    """Stands in for the Qlib cross-check: Spearman rebuilt from scratch with numpy (tied values get average
    ranks by counting, not by pandas), so the check does not reuse the code under test."""
    from validation.ic import rank_ic

    rng = np.random.default_rng(11)
    idx = pd.bdate_range("2022-01-03", periods=200)
    s = pd.Series(np.round(rng.normal(0, 1, 200), 1), index=idx)  # rounding creates ties
    r = pd.Series(0.3 * s.values + rng.normal(0, 1, 200), index=idx)
    def avg_rank(v):
        v = np.asarray(v)
        return np.array([(v < x).sum() + ((v == x).sum() + 1) / 2 for x in v])

    expected = np.corrcoef(avg_rank(s.values), avg_rank(r.values))[0, 1]
    assert abs(rank_ic(s, r) - expected) < 1e-12
