"""Property-based tests (Hypothesis): the statements proved in formal/Formal/Proofs.lean, checked against the
Python that actually runs, over random inputs. The proofs cover the Lean model; these cover the implementation."""
from datetime import datetime, timedelta

import pandas as pd
from hypothesis import given
from hypothesis import strategies as st

from validation.align import to_next_session
from validation.multitest import bh_adjust, t_pvalue
from weighting.model import corroboration_boost, recency_decay

unit = st.floats(min_value=0, max_value=1, allow_nan=False)


@given(st.integers(0, 1000), st.integers(0, 1000))
def test_boost_is_bounded_and_monotone(a, b):
    lo, hi = sorted((a, b))
    assert 1 <= corroboration_boost(lo) <= corroboration_boost(hi) <= 1.5


@given(st.floats(-1e6, 1e7), st.floats(0, 1e7), st.floats(1, 1e6))
def test_decay_is_in_unit_interval_and_never_rises_with_age(age, extra, half_life):
    now, later = recency_decay(age, half_life), recency_decay(age + extra, half_life)
    assert 0 <= later <= now <= 1
    assert abs(recency_decay(half_life, half_life) - 0.5) < 1e-12


@given(st.lists(unit, min_size=1, max_size=60))
def test_bh_q_values_are_between_p_and_one_and_keep_the_order(ps):
    qs = bh_adjust(ps)
    assert all(p - 1e-12 <= q <= 1 + 1e-12 for p, q in zip(ps, qs))
    ordered = [q for _, q in sorted(zip(ps, qs))]
    assert all(a <= b + 1e-12 for a, b in zip(ordered, ordered[1:]))


@given(st.floats(-50, 50), st.integers(1, 200))
def test_p_values_are_probabilities_and_symmetric(t, df):
    p = t_pvalue(t, df)
    assert 0 <= p <= 1 + 1e-12 and abs(p - t_pvalue(-t, df)) < 1e-12


@given(st.sets(st.integers(0, 200), min_size=1, max_size=40), st.sets(st.integers(0, 200), min_size=1, max_size=40))
def test_a_value_is_only_ever_placed_on_a_strictly_later_session(observed, sessions):
    day = lambda n: datetime(2024, 1, 1) + timedelta(days=n)
    obs = pd.Series({day(n): float(n) for n in sorted(observed)})
    index = pd.DatetimeIndex([day(n) for n in sorted(sessions)])
    out = to_next_session(obs, index)
    for when, value in out.items():
        assert when > day(int(value)) and when in index
        assert not any(day(int(value)) < s < when for s in index)  # and it is the first such session
