"""A small autoresearch loop: a proposer writes one factor script at a time, a fixed evaluator scores it, the
ledger counts it. What keeps it honest:

- the proposer only ever sees scores from the DEVELOPMENT window (before DEV_END), and must state the sign first;
- the CONFIRMATION window (DEV_END on) is run once for the few dev survivors and never fed back;
- every proposal, broken ones included, raises the bar for all of them (ledger family size);
- data from the sealed holdout is not in the export at all."""
from __future__ import annotations

import hashlib
import shutil
import tempfile
from pathlib import Path
from typing import Callable

import pandas as pd

from research.evaluate import SANDBOX, daily_ic, lookahead_violations, run_factor, summarize_ic, verdict
from research.ledger import Ledger

DEV_END = pd.Timestamp("2024-01-01")
DEV_MIN_T, KEEP = 2.0, 3
Proposer = Callable[[list[dict]], dict]  # history -> {"name", "hypothesis", "direction", "code"}


def _day(frame):
    return frame.index.get_level_values("datetime")


def score(code: str, data: pd.DataFrame, direction: int, python, root: Path) -> tuple[dict, pd.Series]:
    """Run once on the given data and once with its last quarter cut off (lookahead check), then score the IC."""
    tmp = Path(tempfile.mkdtemp(prefix="auto_", dir=root))
    try:
        dates = _day(data).unique().sort_values()
        cut = dates[int(len(dates) * 0.75)]
        full = run_factor(code, data, tmp / "full", python)
        part = run_factor(code, data[_day(data) < cut], tmp / "cut", python)
        leaks = lookahead_violations(full, part, cut)
        if leaks:
            return {"lookahead_values": leaks}, full
        return summarize_ic(daily_ic(full, data), direction), full
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def confirm(values: pd.Series, data: pd.DataFrame, direction: int, core: list[str] = ()) -> dict:
    """The confirmation window only; no warm-up needed because the sign was stated beforehand."""
    ic = daily_ic(values, data)
    res = summarize_ic(ic[ic.index >= DEV_END], direction, train=0)
    if core:  # informational: the same factor on the names you care about (too few to decide anything alone)
        mine = daily_ic(values[values.index.get_level_values("instrument").isin(core)], data)
        res["core_ic"] = float(mine[mine.index >= DEV_END].mean() * direction)
    return res


def run_loop(propose: Proposer, data: pd.DataFrame, iterations: int, ledger: Ledger, python=SANDBOX,
             work: Path | None = None, keep_going: Callable[[], bool] = lambda: True, log=print,
             core: list[str] = (), universe: str = "US-anon") -> list[dict]:
    root = work or Path.home() / ".cache" / "market-ops" / "work"
    root.mkdir(parents=True, exist_ok=True)
    dev = data[_day(data) < DEV_END]
    history, survivors = [], []
    for i in range(iterations):
        if not keep_going():
            log("stopping: spending limit reached")
            break
        try:
            idea = propose(history)
            code, direction = idea["code"], int(idea["direction"])
        except Exception as e:  # an unusable reply is not a hypothesis
            log(f"{i + 1:>2} no usable proposal: {str(e)[:120]}")
            continue
        spec = f"auto:{hashlib.sha256(code.encode()).hexdigest()[:16]}"
        try:
            hid = ledger.register(spec, direction, "next_day_rank_ic", universe, "autoresearch")
        except ValueError as e:
            log(f"{i + 1:>2} refused: {e}")
            continue
        try:
            res, _ = score(code, dev, direction, python, root)
        except Exception as e:
            res = {"error": str(e)[-300:]}
        entry = {"name": idea.get("name", spec), "hypothesis": idea.get("hypothesis", ""), "direction": direction,
                 "dev": res}
        history.append(entry)
        ledger.record_result(hid, {"window": "dev", "name": entry["name"], **res})
        t = res.get("t_stat", float("nan"))
        log(f"{i + 1:>2} {entry['name'][:40]:40} dev ic={res.get('oos_ic', float('nan')):+.4f} t={t:+.2f}"
            + ("  lookahead!" if "lookahead_values" in res else "  failed" if "error" in res else ""))
        if t == t and t >= DEV_MIN_T and res.get("oos_ic", 0) > 0:
            survivors.append((t, hid, code, direction, entry["name"]))
    out = []
    for _, hid, code, direction, name in sorted(survivors, reverse=True)[:KEEP]:
        _, values = score(code, data, direction, python, root)
        res = confirm(values, data, direction, core)
        res.update(status=verdict(res, ledger.family_size()), family_size=ledger.family_size())
        ledger.record_result(hid, {"window": "confirm", "name": name, **res})
        out.append({"name": name, "direction": direction, "id": hid, "code": code, **res})
        log(f"confirm {name[:40]:40} ic={res.get('oos_ic', float('nan')):+.4f} t={res.get('t_stat', float('nan')):+.2f} -> {res['status']}" + (f"  (core ic={res['core_ic']:+.4f})" if "core_ic" in res else ""))
    log(f"{len(history)} proposals, {len(survivors)} passed development, ledger family size {ledger.family_size()}")
    return out
