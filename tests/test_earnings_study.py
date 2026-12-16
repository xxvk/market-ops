import numpy as np
import pandas as pd

from storage import SqliteStore
from validation.earnings_study import earnings_study, rank_ic


def _store(rows):
    s = SqliteStore(":memory:", use_vec=False)
    s.add_earnings(rows)
    return s


def _world(effect, n=80, seed=3):
    """One symbol with `n` quarterly-ish reports; the day-after return follows the surprise with strength `effect`."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2020-01-01", periods=n * 8 + 40)
    ret = rng.normal(0, 0.01, len(days))
    rows = []
    for i in range(n):
        d = 5 + i * 8
        surprise = float(rng.normal(0, 10))
        ret[d + 1] += effect * surprise / 1000  # lands inside close(d-1) -> close(d+1)
        rows.append(("AAA", f"{days[d].date()}T13:00:00Z", 1.0, 1.0 + surprise / 100, surprise))
    px = pd.DataFrame({"Close": 100 * np.cumprod(1 + ret)}, index=days)
    flat = pd.DataFrame({"Close": [100.0] * len(days)}, index=days)
    return _store(rows), (lambda sym, a, b: flat if sym == "SPY" else px)


def test_planted_surprise_effect_is_found_with_the_fixed_sign():
    s, loader = _world(effect=3.0)
    r = earnings_study(s, loader, "2020-01-01", "2023-01-01", {}, {"AAA": "ai"}, min_events=30)
    allrow = r["rows"][0]
    assert allrow["group"] == "all" and allrow["n"] >= 70 and allrow["ic"] > 0.3 and allrow["fdr_q"] < 0.01
    assert allrow["hit_rate"] > 0.65 and allrow["spread"] > 0


def test_pure_noise_does_not_validate_and_small_groups_are_untested():
    s, loader = _world(effect=0.0)
    r = earnings_study(s, loader, "2020-01-01", "2023-01-01", {}, {"AAA": "ai"}, min_events=30)
    assert all(not (x["fdr_q"] < 0.05) for x in r["rows"])
    tiny = earnings_study(s, loader, "2020-01-01", "2023-01-01", {}, {"AAA": "ai"}, min_events=500)
    assert tiny["n_tests"] == 0 and not any(x["tested"] for x in tiny["rows"])


def test_unreported_and_unpriced_rows_are_skipped():
    s = _store([("AAA", "2020-02-03T13:00:00Z", 1.0, None, None), ("ZZZ", "2020-02-03T13:00:00Z", 1.0, 2.0, 100.0)])
    def loader(sym, a, b):
        raise ValueError("no data")
    r = earnings_study(s, loader, "2020-01-01", "2021-01-01")
    assert r["n_events"] == 0 and r["rows"] == []


def test_rank_ic_needs_variation():
    ic, t, p = rank_ic(pd.Series([1.0] * 10), pd.Series(range(10)))
    assert ic != ic
