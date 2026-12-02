"""Quota guard for the `pwm` (Perplexity Web MCP) CLI. Fails closed: if the remaining quota cannot be read, no query runs.

Only plain `pwm ask` is ever used (1 Pro Search each). Deep research, council and agent modes are never called here."""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

Runner = Callable[[list[str]], subprocess.CompletedProcess]

DEFAULTS = {"reserve_floor": 80, "max_per_run": 10, "max_per_day": 15, "max_per_week": 80}
_ROW = re.compile(r"Pro Search\s*│\s*(\d+)")


def run_cmd(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=180)


def remaining_pro(runner: Runner = run_cmd, refresh: bool = True) -> int | None:
    """Pro Search left this period, parsed from `pwm usage`; None if it cannot be read."""
    p = runner(["pwm", "usage", *(["--refresh"] if refresh else [])])
    m = _ROW.search(p.stdout or "")
    return int(m.group(1)) if p.returncode == 0 and m else None


class Ledger:
    """Append-only JSONL of every call, so per-day and per-run caps hold even if pwm's own counter lags."""

    def __init__(self, path: Path):
        self.path = path

    def append(self, row: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def rows(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(x) for x in self.path.read_text().splitlines() if x.strip()]

    def today(self, now: datetime | None = None) -> int:
        day = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
        return sum(1 for r in self.rows() if r.get("ts", "").startswith(day) and r.get("ok"))


    def last_days(self, days: int, now: datetime | None = None) -> int:
        """Successful calls in the trailing window. pwm's Pro Search quota is a weekly ROLLING one, so a 7-day window matches it."""
        cut = ((now or datetime.now(timezone.utc)) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return sum(1 for r in self.rows() if r.get("ts", "") >= cut and r.get("ok"))


class Budget:
    def __init__(self, ledger: Ledger, limits: dict | None = None, runner: Runner = run_cmd):
        self.ledger, self.runner = ledger, runner
        self.limits = {**DEFAULTS, **(limits or {})}
        self.used_this_run = 0

    def allow(self, now: datetime | None = None) -> tuple[bool, str]:
        lim = self.limits
        if self.used_this_run >= lim["max_per_run"]:
            return False, f"per-run cap {lim['max_per_run']} reached"
        if self.ledger.today(now) >= lim["max_per_day"]:
            return False, f"per-day cap {lim['max_per_day']} reached"
        if self.ledger.last_days(7, now) >= lim["max_per_week"]:
            return False, f"per-week cap {lim['max_per_week']} reached"
        left = remaining_pro(self.runner)
        if left is None:
            return False, "cannot read `pwm usage` (failing closed)"
        if left - 1 < lim["reserve_floor"]:
            return False, f"would drop below reserve floor ({left} left, floor {lim['reserve_floor']})"
        return True, f"{left} Pro Search left"

    def record(self, row: dict) -> None:
        self.used_this_run += 1
        self.ledger.append(row)
