import sys

import numpy as np
import pytest

from research.autoresearch import DEV_END, run_loop
from research.ledger import Ledger
from research.proposer import parse, prompt
from tests.test_research import FACTOR, _data

GOOD = {"name": "vol", "hypothesis": "h", "direction": 1, "code": FACTOR.format(body="np.log(d['$volume'])")}
PEEK = {"name": "peek", "hypothesis": "h", "direction": 1, "code": FACTOR.format(body="d['$close'].groupby(level='instrument').shift(-1)")}


@pytest.fixture
def plain_python(monkeypatch):
    """Run factor scripts with this interpreter: the sandbox itself is covered in test_research."""
    import subprocess

    real = subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda args, **kw: real(args, **{**kw, "env": None}))
    return sys.executable


def test_loop_hides_the_confirmation_window_and_counts_every_try(tmp_path, plain_python):
    data = _data(n_days=1600, planted=0.004)  # 2021 .. 2027: development before 2024, confirmation after
    seen, replies = [], [GOOD, PEEK, {"name": "broken"}, {**GOOD, "name": "vol again"}]

    def propose(history):
        seen.append([dict(h) for h in history])
        return replies[len(seen) - 1]

    led = Ledger(tmp_path / "l.jsonl")
    out = run_loop(propose, data, 4, led, python=plain_python, work=tmp_path, log=lambda *a: None)
    assert led.family_size() == 2  # the unusable reply is not a hypothesis; the same code twice is one
    assert out and out[0]["status"] == "candidate" and out[0]["folds"] >= 5
    assert "confirm" not in str(seen) and "lookahead_values" in seen[2][1]["dev"]
    dev_folds = seen[1][0]["dev"]["folds"]
    days = data.index.get_level_values(0)
    assert dev_folds == (days[days < DEV_END].nunique() - 1 - 250) // 60  # development data only was scored
    windows = [r["window"] for r in led.records() if r["kind"] == "result"]
    assert windows.count("dev") == 3 and windows[-1] == "confirm"


def test_loop_stops_when_the_money_runs_out(tmp_path, plain_python):
    calls = []
    run_loop(lambda h: calls.append(1) or GOOD, _data(n_days=60), 5, Ledger(tmp_path / "l.jsonl"), python=plain_python,
             work=tmp_path, keep_going=lambda: len(calls) < 2, log=lambda *a: None)
    assert len(calls) == 2


def test_proposer_reply_must_state_a_sign_and_prompt_carries_no_confirmation_data():
    with pytest.raises(ValueError, match="direction"):
        parse('{"name": "x", "code": "y", "direction": 0}')
    text = prompt([{"name": "a", "hypothesis": "h", "direction": 1, "dev": {"oos_ic": 0.01, "t_stat": 1.0}}])
    assert "2018-2023" in text and "confirm" not in text.lower() and np.isfinite(len(text))
