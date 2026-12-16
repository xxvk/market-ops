import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from research import budget
from research.evaluate import daily_ic, judge, lookahead_violations, summarize_ic
from research.export import FIELDS, export, panel
from research.ledger import HOLDOUT_START
from storage import SqliteStore
from weighting.watchlist import Entry, Watchlist

CONDA_PYTHON = Path("/opt/homebrew/Caskroom/miniforge/base/envs/rdagent4qlib/bin/python")
mac_sandbox = pytest.mark.skipif(not (sys.platform == "darwin" and CONDA_PYTHON.exists()),
                                 reason="needs macOS and the rdagent4qlib conda env")


def _data(n_days=900, n_names=20, planted=0.0, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    signal = rng.normal(0, 1, (n_days, n_names))
    ret = rng.normal(0, 0.01, (n_days, n_names))
    ret[1:] += planted * signal[:-1]  # today's volume predicts tomorrow's return
    close = 100 * np.cumprod(1 + ret, axis=0)
    idx = pd.MultiIndex.from_product([dates, [f"S{i:03d}" for i in range(n_names)]], names=["datetime", "instrument"])
    base = {"$open": close, "$close": close, "$high": close, "$low": close, "$volume": 1e6 * np.exp(signal), "$factor": np.ones_like(close)}
    return pd.DataFrame({k: v.ravel() for k, v in base.items()}, index=idx)[FIELDS]


def test_export_is_anonymous_stops_before_the_holdout_and_writes_qlib_bins(tmp_path):
    store = SqliteStore(":memory:", use_vec=False)
    rows = [(d.date().isoformat(), 1.0, 2.0, 0.5, 1.5, 10.0) for d in pd.bdate_range("2026-12-01", "2026-12-31")]
    store.add_daily("REAL", True, rows, "2026-12-01", "2027-01-01")
    wl = Watchlist({}, [Entry("REAL", "US", "r", ("x",))])
    data, mapping = panel(store, wl)
    assert mapping == {"S001": "REAL"} and data.index.get_level_values("datetime").max() < pd.Timestamp(HOLDOUT_START)
    info = export(store, wl, tmp_path / "w", tmp_path / "map.json")
    assert info["symbols"] == 1 and "REAL" not in (tmp_path / "w" / "qlib_data" / "instruments" / "all.txt").read_text()
    close = np.fromfile(tmp_path / "w" / "qlib_data" / "features" / "s001" / "close.day.bin", dtype="<f4")
    assert close[0] == 0 and len(close) == info["rows"] + 1 and close[1] == 1.5
    assert pd.read_hdf(tmp_path / "w" / "factor_data" / "daily_pv.h5").columns.tolist() == FIELDS


def test_judge_maths_planted_effect_passes_noise_does_not():
    good, noise = _data(planted=0.004), _data(planted=0.0, seed=1)
    for data, expect in ((good, True), (noise, False)):
        res = summarize_ic(daily_ic(np.log(data["$volume"]), data), 1)
        assert res["folds"] >= 5 and (res["t_stat"] >= 3) == expect
    assert summarize_ic(daily_ic(np.log(good["$volume"]), good), -1)["oos_ic"] < 0  # the sign is the proposer's promise


def test_lookahead_violations_counts_values_that_needed_later_data():
    data = _data(n_days=50)
    cut = data.index.get_level_values(0).unique()[30]
    honest = lambda d: d["$close"].groupby(level="instrument").pct_change()
    peeking = lambda d: d["$close"].groupby(level="instrument").shift(-1)
    short = data[data.index.get_level_values(0) < cut]
    assert lookahead_violations(honest(data), honest(short), cut) == 0
    assert lookahead_violations(peeking(data), peeking(short), cut) == 20  # one day of every name


FACTOR = """
import pandas as pd, numpy as np
d = pd.read_hdf("daily_pv.h5", key="data")
out = {body}
out.to_frame("f").to_hdf("result.h5", key="data")
"""


@mac_sandbox
def test_judge_runs_factor_code_in_the_sandbox_and_rejects_peeking():
    data = _data(planted=0.004)  # default python=SANDBOX: the conda interpreter inside sandbox-exec
    probe = judge(FACTOR.format(body="np.log(d['$volume'])"), data, 1, family=1)
    assert probe["status"] == "candidate"
    leak = judge(FACTOR.format(body="d['$close'].groupby(level='instrument').shift(-1)"), data, 1, family=1)
    assert leak["status"] == "rejected_lookahead" and leak["lookahead_values"] > 0
    many = judge(FACTOR.format(body="np.log(d['$volume'])"), data, 1, family=10**12)
    assert many["status"] == "not_validated"  # enough tries and the same evidence stops counting


@mac_sandbox
def test_generated_code_cannot_reach_private_files_or_the_network():
    home = str(Path.home())
    body = f"""(lambda: __import__('os').listdir({home!r}))()"""
    for code in (FACTOR.format(body=body), "import socket\nsocket.create_connection(('1.1.1.1', 443), timeout=3)\n"):
        with pytest.raises(RuntimeError, match="PermissionError|Operation not permitted"):
            judge(code, _data(n_days=20), 1, family=1)


def test_budget_refuses_peak_hours_and_the_monthly_cap(tmp_path):
    peak, night = datetime(2026, 12, 14, 2, tzinfo=timezone.utc), datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
    weekend = datetime(2026, 12, 12, 2, tzinfo=timezone.utc)
    assert budget.is_peak(peak) and not budget.is_peak(night) and not budget.is_peak(weekend)
    path = tmp_path / "s.jsonl"
    with pytest.raises(RuntimeError, match="peak"):
        budget.check(peak, path=path)
    assert budget.check(peak, allow_peak=True, path=path) == 5.0
    budget.record(night, 98.0, "t", path)
    assert budget.check(night, path=path) == pytest.approx(2.0)
    budget.record(night, 3.0, "t", path)
    with pytest.raises(RuntimeError, match="cap"):
        budget.check(night, path=path)


def test_template_patch_is_idempotent_and_loud_when_the_template_changes(tmp_path):
    from research.rdagent.patch_templates import patch

    folder = tmp_path / "rdagent" / "scenarios" / "qlib" / "experiment" / "factor_template"
    folder.mkdir(parents=True)
    conf = folder / "conf_baseline.yaml"
    conf.write_text('provider_uri: "~/x"\nregion: cn\nmarket: &market csi300\nbenchmark: &benchmark SH000300\n'
                    "topk: 50\nn_drop: 5\nlimit_threshold: 0.095\n")
    patch(tmp_path, "/data/q")
    patch(tmp_path, "/data/q")
    assert 'provider_uri: "/data/q"' in conf.read_text() and "benchmark: &benchmark BENCH" in conf.read_text()
    conf.write_text("something: else\n")
    with pytest.raises(SystemExit, match="nothing matches"):
        patch(tmp_path, "/data/q")


def test_warm_up_decides_the_sign_when_none_was_promised():
    data = _data(planted=-0.004)
    res = summarize_ic(daily_ic(np.log(data["$volume"]), data), 0)
    assert res["direction"] == -1 and res["oos_ic"] > 0


def test_balance_counts_a_yuan_only_account_that_also_lists_an_empty_usd_wallet():
    infos = [{"currency": "USD", "total_balance": "0.00"}, {"currency": "CNY", "total_balance": "382.64"}]
    assert budget.usd_value(infos) == pytest.approx(382.64 / 6.5)
    assert budget.usd_value(infos) - budget.usd_value([infos[0], {"currency": "CNY", "total_balance": "350.14"}]) == pytest.approx(5.0)
    with pytest.raises(RuntimeError, match="cannot value"):
        budget.usd_value([{"currency": "EUR", "total_balance": "5"}])


def test_the_gate_tightens_with_the_number_of_ideas_tried():
    from research.evaluate import verdict

    res = {"folds": 33, "oos_ic": 0.021, "t_stat": 3.37, "p_value": 0.002}
    assert verdict(res, 1) == verdict(res, 15) == "candidate" and verdict(res, 26) == "not_validated"
    assert verdict({**res, "folds": 3}, 1) == "insufficient" and verdict({"lookahead_values": 2}, 1) == "rejected_lookahead"
