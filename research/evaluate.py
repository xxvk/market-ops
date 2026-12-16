"""The fixed judge for proposed factors. The proposer (RD-Agent or anyone) never edits this file and its own
backtest numbers are ignored.

A factor is a script that reads ./daily_pv.h5 and writes ./result.h5 (RD-Agent's convention). It is run in the
sandbox, then: (1) lookahead check: cut off the last part of the data, rerun, earlier values must not change;
(2) daily cross-sectional rank IC against the next day's return, averaged over 60-day test windows; (3) the same
t / FDR gate as every other signal, with the family size taken from the ledger."""
from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from validation.multitest import t_pvalue
from validation.walkforward import MIN_FOLDS

SANDBOX = Path(__file__).resolve().parent / "rdagent" / "sandbox-python"
MIN_NAMES = 10  # fewer names than this on a day and a rank correlation across stocks says nothing


def run_factor(code: str, data: pd.DataFrame, work: Path, python: str | Path = SANDBOX, timeout: int = 600) -> pd.Series:
    """Run one factor script on `data` inside `work` (which must be under the sandbox workspace)."""
    work.mkdir(parents=True, exist_ok=True)
    data.to_hdf(work / "daily_pv.h5", key="data")
    (work / "factor.py").write_text(code)
    proc = subprocess.run([str(python), "factor.py"], cwd=work, capture_output=True, text=True, timeout=timeout,
                          env={"SANDBOX_WORK": str(work), "HOME": str(Path.home()), "PATH": "/usr/bin:/bin"})
    if proc.returncode or not (work / "result.h5").exists():
        raise RuntimeError(f"factor failed (exit {proc.returncode}): {(proc.stderr or proc.stdout)[-400:]}")
    out = pd.read_hdf(work / "result.h5")
    return (out.iloc[:, 0] if isinstance(out, pd.DataFrame) else out).sort_index()


def lookahead_violations(full: pd.Series, truncated: pd.Series, cut: pd.Timestamp, tol: float = 1e-8) -> int:
    """How many values dated before `cut` differ between the full run and the run without later data."""
    keep = lambda s: s[s.index.get_level_values("datetime") < cut]
    a, b = keep(full).align(keep(truncated))
    same = (a.isna() & b.isna()) | ((a - b).abs() <= tol * (1 + a.abs()))
    return int((~same).sum())


def daily_ic(values: pd.Series, data: pd.DataFrame) -> pd.Series:
    close = data["$close"].unstack("instrument")
    target = (close.shift(-1) / close - 1).stack()
    joined = pd.concat({"f": values, "r": target}, axis=1).replace([np.inf, -np.inf], np.nan).dropna()
    out = {}
    for day, g in joined.groupby(level="datetime"):
        if len(g) >= MIN_NAMES and g["f"].nunique() > 1:
            out[day] = g["f"].rank().corr(g["r"].rank())
    return pd.Series(out, dtype=float).sort_index()


def summarize_ic(ic: pd.Series, direction: int, test: int = 60, train: int = 250) -> dict:
    """Mean signed IC per non-overlapping test window after a warm-up of `train` days, then a t over windows.

    direction 0: the proposer promised no sign, so it is read from the warm-up days only (never from the test
    windows) and then held fixed."""
    if direction == 0:
        direction = 1 if ic.iloc[:train].mean() >= 0 else -1
    ic = ic.iloc[train:] * direction
    folds = [ic.iloc[i:i + test].mean() for i in range(0, len(ic) - test + 1, test)]
    n = len(folds)
    if n < MIN_FOLDS:
        return {"direction": direction, "folds": n, "oos_ic": float("nan"), "t_stat": float("nan"), "p_value": float("nan")}
    mean, sd = float(np.mean(folds)), float(np.std(folds, ddof=1))
    t = mean / (sd / math.sqrt(n)) if sd > 0 else float("nan")
    return {"direction": direction, "folds": n, "oos_ic": mean, "t_stat": t, "p_value": t_pvalue(t, n - 1) if t == t else float("nan")}


def verdict(res: dict, family: int) -> str:
    """The gate, applied with the number of hypotheses tried so far (Bonferroni over the ledger's family)."""
    if "lookahead_values" in res:
        return "rejected_lookahead"
    if res["folds"] < MIN_FOLDS:
        return "insufficient"
    p = res["p_value"]
    ok = p == p and res["oos_ic"] > 0 and res["t_stat"] >= 3 and min(1.0, p * max(family, 1)) < 0.05
    return "candidate" if ok else "not_validated"


def judge(code: str, data: pd.DataFrame, direction: int, family: int, python: str | Path = SANDBOX,
          work_root: Path | None = None) -> dict:
    """`family` = hypotheses registered in the ledger so far: the Bonferroni bar rises with every idea tried."""
    root = work_root or Path.home() / ".cache" / "market-ops" / "work"
    root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="judge_", dir=root))
    try:
        dates = data.index.get_level_values("datetime").unique().sort_values()
        cut = dates[int(len(dates) * 0.75)]
        full = run_factor(code, data, tmp / "full", python)
        part = run_factor(code, data[data.index.get_level_values("datetime") < cut], tmp / "cut", python)
        leaks = lookahead_violations(full, part, cut)
        if leaks:
            return {"status": "rejected_lookahead", "lookahead_values": leaks}
        res = summarize_ic(daily_ic(full, data), direction)
        return {"status": verdict(res, family), "family_size": family, **res}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
