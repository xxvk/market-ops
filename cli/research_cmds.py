"""`research-export`, `research-run` (RD-Agent proposes), `research-eval` (our evaluator judges)."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from research import budget, universe
from research.export import export
from research.ledger import Ledger
from weighting.model import PRIVATE_DIR
from weighting.watchlist import load_watchlist

ROOT = Path(__file__).resolve().parent.parent
HOME_CACHE = Path.home() / ".cache" / "market-ops"
WORK, REPO = HOME_CACHE / "work", HOME_CACHE / "RD-Agent"


def research_export(narrow: bool = False) -> None:
    from storage import SqliteStore

    wl, extra = load_watchlist(), {}
    if not narrow and universe.MEMBERS_PATH.exists():
        core, source = universe.core_symbols(wl)
        extra = {"universe": json.loads(universe.MEMBERS_PATH.read_text()), "core": core,
                 "wide": SqliteStore(universe.DB_PATH, use_vec=False)}
        print(f"research universe: index members plus {len(core)} core names from {source}")
    info = export(SqliteStore(use_vec=False), wl, WORK, PRIVATE_DIR / "research" / "symbol_map.json", **extra)
    print(f"exported {info['symbols']} anonymised US stocks, {info['rows']} rows, {info['first']} .. {info['last']} -> {WORK}")


def universe_update() -> None:
    from storage import SqliteStore
    from validation.data import default_end

    names = universe.members()
    wl = load_watchlist()
    core, source = universe.core_symbols(wl)
    universe.MEMBERS_PATH.parent.mkdir(parents=True, exist_ok=True)
    universe.MEMBERS_PATH.write_text(json.dumps(names, indent=1))
    store = SqliteStore(universe.DB_PATH, use_vec=False)
    everything = sorted(set(names) | set(core) | {"SPY"})
    missing = universe.update_prices(store, everything, default_end())
    print(f"{len(names)} index members, {len(core)} core ({source}); prices for {len(everything) - len(missing)} symbols"
          + (f"; no data: {', '.join(missing[:12])}" if missing else ""))


def install_sandbox() -> Path:
    """Copy the wrapper and profile next to the workspace: paths can end up in error messages sent to the model,
    so they should not carry the location of this repository."""
    target = HOME_CACHE / "bin"
    target.mkdir(parents=True, exist_ok=True)
    for name in ("sandbox-python", "factor.sb"):
        shutil.copy(ROOT / "research" / "rdagent" / name, target / name)
    return target / "sandbox-python"


def agent_env(run_dir: Path) -> dict:
    return {**os.environ, "CHAT_MODEL": "deepseek/deepseek-flash", "EMBEDDING_MODEL": "ollama/bge-m3",
            "OLLAMA_API_BASE": "http://127.0.0.1:11434", "MODEL_CoSTEER_env_type": "conda",
            "FACTOR_CoSTEER_data_folder": str(WORK / "factor_data"),
            "FACTOR_CoSTEER_data_folder_debug": str(WORK / "factor_data_debug"),
            "FACTOR_CoSTEER_python_bin": str(install_sandbox()), "SANDBOX_WORK": str(WORK),
            "BACKEND": "rdagent.oai.backend.LiteLLMAPIBackend",
            "MLFLOW_ALLOW_FILE_STORE": "true",  # qlib still records runs as files; newer MLflow refuses by default
            "QLIB_FACTOR_train_start": "2018-01-01", "QLIB_FACTOR_train_end": "2022-12-31",
            "QLIB_FACTOR_valid_start": "2023-01-01", "QLIB_FACTOR_valid_end": "2023-12-31",
            "QLIB_FACTOR_test_start": "2024-01-01", "QLIB_FACTOR_test_end": "2026-12-10",
            "PATH": f"/opt/homebrew/opt/coreutils/libexec/gnubin:{os.environ.get('PATH', '')}"}


def research_run(loops: int, allow_peak: bool) -> None:
    cap = budget.check(datetime.now(timezone.utc), allow_peak)
    if not os.environ.get("DEEPSEEK_API_KEY"):
        raise SystemExit("DEEPSEEK_API_KEY is not set in this shell")
    if not (WORK / "factor_data" / "daily_pv.h5").exists():
        raise SystemExit("nothing exported yet: run `research-export` first")
    subprocess.run(["conda", "run", "-n", "rdagent", "python", str(ROOT / "research" / "rdagent" / "patch_templates.py"),
                    str(REPO), str(WORK / "qlib_data")], check=True)
    run_dir = WORK / "run"
    run_dir.mkdir(parents=True, exist_ok=True)
    before = budget.balance_usd()
    proc = subprocess.Popen(["conda", "run", "-n", "rdagent", "--no-capture-output", "rdagent", "fin_factor", "--loop-n", str(loops)],
                            cwd=run_dir, env=agent_env(run_dir), start_new_session=True)
    try:
        while proc.poll() is None:
            time.sleep(30)
            spent = before - budget.balance_usd()
            if spent > cap:
                print(f"spent ${spent:.2f}, over this run's cap ${cap:.2f}: stopping")
                os.killpg(proc.pid, signal.SIGTERM)  # only the process group this command started
                break
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
        spent = max(0.0, before - budget.balance_usd())
        budget.record(datetime.now(timezone.utc), spent, f"fin_factor loops={loops}")
        print(f"run cost ${spent:.4f}; this month ${budget.month_spent(datetime.now(timezone.utc)):.2f}")


def research_eval(workspace: Path | None = None) -> None:
    import pandas as pd

    from research.evaluate import judge, verdict

    data = pd.read_hdf(WORK / "factor_data" / "daily_pv.h5", key="data")
    ledger, seen = Ledger(), set()
    scripts = sorted((workspace or WORK / "run" / "git_ignore_folder" / "RD-Agent_workspace").glob("*/factor.py"))
    if not scripts:
        print("no proposed factors found: run `research-run` first")
    judged = []
    for script in scripts:
        code = script.read_text()
        spec = hashlib.sha256(code.encode()).hexdigest()[:16]
        if spec in seen:
            continue
        seen.add(spec)
        try:
            res = judge(code, data, 0, family=1)
        except Exception as e:  # a broken proposal still counts as a try
            res = {"status": "failed", "error": str(e)[-200:]}
        hid = ledger.register(f"rdagent:{spec}", res.get("direction", 1), "next_day_rank_ic", "US-anon", "rdagent")
        judged.append((script.parent.name[:12], hid, res))
    family = ledger.family_size()  # everything tried counts, so the gate is applied only after all are registered
    for name, hid, res in judged:
        if res["status"] != "failed":
            res.update(status=verdict(res, family), family_size=family)
        ledger.record_result(hid, res)
        print(f"{name}  {res['status']:20} ic={res.get('oos_ic', float('nan')):.4f} t={res.get('t_stat', float('nan')):.2f}")
    print(f"ledger: {ledger.family_size()} hypotheses registered ({ledger.path})")
