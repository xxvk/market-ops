"""Differential test: the proved Lean definitions (compiled to formal/.lake/build/bin/model) against Python on
the same random inputs. Skipped when the model is not built (`cd formal && lake build`)."""
import os
import random
import subprocess
from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path

import pandas as pd
import pytest

import aggregation.score as score
from research.evaluate import verdict
from validation.align import to_next_session
from validation.doc_events import event_day
from validation.walkforward import fold_starts
from validation.multitest import bh_adjust
from weighting.model import Signal, corroboration_boost

MODEL = Path(__file__).resolve().parent.parent / "formal" / ".lake" / "build" / "bin" / "model"
# CI sets MARKET_OPS_REQUIRE_LEAN: there a missing model is a failure, not a skip.
pytestmark = pytest.mark.skipif(not MODEL.exists() and not os.environ.get("MARKET_OPS_REQUIRE_LEAN"),
                                reason="Lean model not built (cd formal && lake build)")


def lean(lines: list[str]) -> list[str]:
    out = subprocess.run([str(MODEL)], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=120, check=True)
    return out.stdout.strip().splitlines()


def frac(x: float) -> str:
    f = Fraction(x)
    return f"{f.numerator}/{f.denominator}"


def test_boost_matches():
    assert [float(Fraction(v)) for v in lean([f"boost {n}" for n in range(40)])] == [corroboration_boost(n) for n in range(40)]


def test_bh_matches_on_random_p_values():
    rng = random.Random(1)
    cases = [sorted(rng.random() ** 3 for _ in range(rng.randint(1, 40))) for _ in range(150)]
    got = lean(["bh " + " ".join(frac(p) for p in ps) for ps in cases])
    for ps, line in zip(cases, got):
        assert [float(Fraction(v)) for v in line.split()] == pytest.approx(bh_adjust(ps), abs=1e-12)


def test_aggregate_matches_the_production_aggregation(monkeypatch):
    rng = random.Random(2)
    cases = [[(rng.random() * (rng.random() > 0.1), rng.uniform(-1, 1)) for _ in range(rng.randint(0, 12))] for _ in range(200)]
    got = lean(["aggregate " + " ".join(f"{frac(w)} {frac(s)}" for w, s in xs) for xs in cases])
    for xs, line in zip(cases, got):
        weights = iter([w for w, _ in xs])
        monkeypatch.setattr(score, "signal_weight", lambda *a, **k: next(weights))
        signals = [Signal("s", "d", "T", datetime(2026, 1, 1), s) for _, s in xs]
        assert score.aggregate(None, signals, "T", datetime(2026, 1, 1))["prediction"] == pytest.approx(float(Fraction(line)), abs=1e-9)


def test_next_session_matches():
    rng = random.Random(3)
    base = pd.Timestamp("2024-01-01")
    cases = [(rng.randint(0, 60), sorted(rng.sample(range(80), rng.randint(1, 30)))) for _ in range(300)]
    got = lean([f"next {d} " + " ".join(map(str, ss)) for d, ss in cases])
    for (d, ss), line in zip(cases, got):
        out = to_next_session(pd.Series([1.0], index=[base + pd.Timedelta(days=d)]), pd.DatetimeIndex([base + pd.Timedelta(days=s) for s in ss]))
        assert line == ("none" if out.empty else str((out.index[0] - base).days))


def test_fold_starts_match():
    rng = random.Random(4)
    cases = [(rng.randint(0, 2000), rng.randint(0, 300), rng.randint(1, 120)) for _ in range(300)]
    got = lean([f"folds {n} {tr} {te}" for n, tr, te in cases] + ["folds 0 0 1"])
    for (n, tr, te), line in zip(cases, got):
        assert [int(v) for v in line.split()] == list(fold_starts(n, tr, te))


def test_event_day_matches_the_one_the_event_studies_use():
    rng = random.Random(5)
    base = datetime(2024, 1, 1)
    cases = [(rng.randint(0, 60), rng.choice([0, 1]), sorted(rng.sample(range(90), rng.randint(1, 30)))) for _ in range(300)]
    got = lean([f"event {d} {a} " + " ".join(map(str, ss)) for d, a, ss in cases])
    for (d, after, ss), line in zip(cases, got):
        local = base + timedelta(days=d, hours=16 if after else 9)  # exchange closes 15:00 in this example
        known = local.strftime("%Y-%m-%dT%H:%M:%SZ")
        day = event_day(known, pd.DatetimeIndex([base + timedelta(days=s) for s in ss]), "UTC", "15:00")
        assert line == ("none" if day is None else str((day - base).days))


def test_the_gate_matches():
    rng = random.Random(6)
    cases = []
    while len(cases) < 600:
        folds, family = rng.randint(0, 40), rng.randint(0, 60)
        ic, t, p = rng.uniform(-0.05, 0.05), rng.uniform(0, 6), rng.random() ** 4
        if abs(p * max(family, 1) - 0.05) < 1e-9:  # floats and exact rationals may legitimately differ on the boundary
            continue
        cases.append((folds, family, ic, t, p, rng.random() < 0.1))
    got = lean([f"gate {f} {m} {frac(ic)} {frac(t)} {frac(p)} {frac(0.05)} {int(leak)}" for f, m, ic, t, p, leak in cases])
    hits = 0
    for (f, m, ic, t, p, leak), line in zip(cases, got):
        res = {"folds": f, "oos_ic": ic, "t_stat": t, "p_value": p, **({"lookahead_values": 3} if leak else {})}
        assert (line == "1") == (verdict(res, m) == "candidate")
        hits += line == "1"
    assert hits > 20  # the random cases really exercise both answers
