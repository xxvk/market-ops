import numpy as np
import pandas as pd

from validation.earnings_drift import drift_study, newey_west_t, weekly_ics


def _events(effect, weeks=80, per_week=25, seed=1, season=0.0):
    """Synthetic events: drift = effect * surprise-rank + noise (+ a shared weekly shock that fools a pooled test)."""
    rng = np.random.default_rng(seed)
    rows = []
    for w in range(weeks):
        day = pd.Timestamp("2020-01-06") + pd.Timedelta(weeks=w)
        shock = rng.normal(0, season)
        for _ in range(per_week):
            s = rng.normal(0, 10)
            rows.append({"day": day, "surprise": s, "ar": 0.0, "symbol": "S", "domain": "d", "market": "US",
                         "drift5": effect * s / 100 + rng.normal(0, 0.03) + shock, "drift20": effect * s / 100 + rng.normal(0, 0.05) + shock})
    return pd.DataFrame(rows)


def test_planted_drift_is_found_and_noise_is_not():
    hit = drift_study(_events(effect=0.15), min_weeks=20)
    r = [x for x in hit["rows"] if x["group"] == "all" and x["horizon"] == 5][0]
    assert r["ic_week"] > 0.1 and r["fdr_q"] < 0.01 and r["spread"] > 0
    flat = drift_study(_events(effect=0.0), min_weeks=20)
    assert all(not (x["fdr_q"] < 0.05) for x in flat["rows"] if x["fdr_q"] == x["fdr_q"])


def test_weekly_inference_is_stricter_than_pooled_when_events_cluster():
    # the shock is the same for every company in a week and unrelated to the surprise: clustering inflates the pooled t only
    ev = _events(effect=0.0, season=0.05, seed=5)
    r = [x for x in drift_study(ev, min_weeks=20)["rows"] if x["group"] == "all" and x["horizon"] == 5][0]
    assert abs(r["t_nw"]) < 3.0 and r["n"] == 2000


def test_newey_west_matches_plain_t_without_autocorrelation_and_grows_se_with_it():
    rng = np.random.default_rng(0)
    iid = pd.Series(rng.normal(0.1, 1, 400))
    plain = iid.mean() / (iid.std(ddof=0) / np.sqrt(400))
    assert abs(newey_west_t(iid, 0) - plain) < 1e-6
    sticky = pd.Series(np.convolve(rng.normal(0, 1, 420), np.ones(20) / 20, "valid")[:400] + 0.05)
    assert abs(newey_west_t(sticky, 5)) < abs(newey_west_t(sticky, 0))


def test_weeks_with_too_few_events_are_dropped():
    ev = _events(0.1, weeks=10, per_week=5)
    assert len(weekly_ics(ev, "drift5", min_week=10)) == 0
