"""`autoresearch` (our own loop) and `qlib-bench` (the benchmark and cross-check)."""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone

from cli.research_cmds import ROOT, WORK
from research import budget
from research.ledger import Ledger
from weighting.model import PRIVATE_DIR


def autoresearch(iterations: int, allow_peak: bool) -> None:
    import pandas as pd

    from research.autoresearch import run_loop
    from research.proposer import deepseek

    cap = budget.check(datetime.now(timezone.utc), allow_peak)
    if not os.environ.get("DEEPSEEK_API_KEY"):
        raise SystemExit("DEEPSEEK_API_KEY is not set in this shell")
    data = pd.read_hdf(WORK / "factor_data" / "daily_pv.h5", key="data")
    before = budget.balance_usd()
    try:
        core_file = PRIVATE_DIR / "research" / "core_codes.json"
        core = json.loads(core_file.read_text()) if core_file.exists() else []
        wide = data.index.get_level_values("instrument").nunique() > 100
        winners = run_loop(deepseek, data, iterations, Ledger(), keep_going=lambda: before - budget.balance_usd() < cap,
                           core=core if wide else [], universe="US-large-anon" if wide else "US-anon")
    finally:
        spent = max(0.0, before - budget.balance_usd())
        budget.record(datetime.now(timezone.utc), spent, f"autoresearch iterations={iterations}")
        print(f"run cost ${spent:.4f}; this month ${budget.month_spent(datetime.now(timezone.utc)):.2f}")
    out = PRIVATE_DIR / "research" / "factors"
    out.mkdir(parents=True, exist_ok=True)
    for w in winners:  # keep the code of whatever was confirmed or nearly, outside git
        (out / f"{w['id']}.py").write_text(f"# {w['name']} direction={w['direction']} status={w['status']}\n{w['code']}")


def qlib_bench() -> None:
    import pandas as pd

    from research.evaluate import daily_ic, summarize_ic

    out = WORK / "bench"
    subprocess.run(["conda", "run", "-n", "rdagent4qlib", "python", str(ROOT / "research" / "qlib_bench.py"),
                    str(WORK / "qlib_data"), str(out)], check=True, capture_output=True, text=True, cwd=WORK)
    data = pd.read_hdf(WORK / "factor_data" / "daily_pv.h5", key="data")
    theirs = json.loads((out / "qlib_ic.json").read_text())
    print(f"{'benchmark (2024 on)':22}{'qlib rank IC':>13}{'our rank IC':>13}{'folds':>7}{'t':>7}")
    for name, q in theirs.items():
        ic = daily_ic(pd.read_hdf(out / f"{name}.h5", key="data")["f"], data)
        ic = ic[ic.index >= "2024-01-01"]
        res = summarize_ic(ic, 1, train=0)
        print(f"{name:22}{q:>+13.4f}{ic.mean():>+13.4f}{res['folds']:>7}{res['t_stat']:>+7.2f}")
