import numpy as np
import pandas as pd

from ingestion.fred import series
from validation.fred_pipeline import fred_signal, run_fred_validation

CSV = "observation_date,DGS10\n2024-01-02,4.00\n2024-01-03,4.10\n2024-01-04,.\n2024-01-05,3.90\n"


def test_series_parses_missing_values_and_caches(tmp_path):
    s = series("DGS10", lambda url, p: CSV, tmp_path)
    assert list(s.values) == [4.0, 4.1, 3.9] and s.index[0] == pd.Timestamp("2024-01-02")
    assert list(series("DGS10", lambda *a: 1 / 0, tmp_path).values) == [4.0, 4.1, 3.9]  # served from the cache


def test_signal_is_placed_after_the_observation_date_and_signed():
    idx = pd.bdate_range("2024-01-02", periods=6)
    obs = pd.Series([4.0, 4.2, 4.1], index=idx[:3])  # changes dated idx[1] (+0.2) and idx[2] (-0.1)
    sig = fred_signal(obs, idx, direction=-1)
    assert sig.index[0] == idx[2] and abs(sig.iloc[0] + 0.2) < 1e-12  # usable the day AFTER, sign flipped
    assert sig.index[1] == idx[3] and abs(sig.iloc[1] - 0.1) < 1e-12


def test_signal_is_causal_under_truncation():
    idx = pd.bdate_range("2022-01-03", periods=300)
    obs = pd.Series(np.cumsum(np.random.default_rng(0).normal(0, 0.05, 300)) + 3, index=idx)
    cut = 200
    full, part = fred_signal(obs, idx, -1), fred_signal(obs.iloc[:cut], idx[:cut], -1)
    pd.testing.assert_series_equal(full.reindex(idx[:cut]), part.reindex(idx[:cut]), check_names=False)


def test_informative_series_gets_a_prior_and_noise_does_not(tmp_path):
    cfg = tmp_path / "f.yaml"
    cfg.write_text("signals:\n  y:\n    series: S\n    direction: -1\n")
    for informative in (True, False):
        rng = np.random.default_rng(3)
        n = 1200
        idx = pd.bdate_range("2019-01-02", periods=n)
        d = rng.normal(0, 0.05, n)
        ret = rng.normal(0, 0.01, n)
        if informative:  # return on day t+1 depends on the change dated t-1 (one-day publication lag)
            ret[2:] += -0.12 * d[:-2]
        close = 100 * np.cumprod(1 + ret)
        px = pd.DataFrame({"Open": close, "High": close, "Low": close, "Close": close, "Volume": 1}, index=idx)
        csv = "observation_date,S\n" + "\n".join(f"{t.date()},{v:.4f}" for t, v in zip(idx, 3 + np.cumsum(d)))
        sub = tmp_path / str(informative)
        res = run_fred_validation(lambda u, p: csv, "2019-01-01", "2024-12-31", ["FAKE"], loader=lambda s, a, b: px,
                                  config=cfg, cache_dir=sub)
        assert (res[0]["suggested_prior"] > 0) == informative
