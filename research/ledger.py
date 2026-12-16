"""Append-only hypothesis ledger. A machine or a person registers a hypothesis (what, which sign, which target,
which universe) BEFORE it is evaluated; evaluations are appended, never edited. The number of registered
hypotheses is the family the FDR correction has to cover, so searching more costs more.

Sealed holdout: proposers only ever see data before HOLDOUT_START; later data is for forward confirmation."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from weighting.model import PRIVATE_DIR

HOLDOUT_START = "2026-12-15"


def default_path() -> Path:
    return PRIVATE_DIR / "research" / "ledger.jsonl"


def hypothesis_id(spec: str, direction: int, target: str, universe: str) -> str:
    """Same formula, sign, target and universe = same hypothesis (whitespace ignored), however often proposed."""
    key = "|".join(["".join(spec.split()), str(direction), target, universe])
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def proposer_view(data: pd.DataFrame | pd.Series, holdout_start: str = HOLDOUT_START):
    """What a proposer may look at: everything strictly before the holdout (date index or (date, ...) MultiIndex)."""
    dates = data.index.get_level_values(0)
    return data[dates < pd.Timestamp(holdout_start)]


class Ledger:
    def __init__(self, path: Path | None = None):
        self.path = path or default_path()

    def records(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text().splitlines() if line.strip()]

    def _append(self, record: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        record["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.path.open("a") as f:
            f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")

    def registered(self) -> dict[str, dict]:
        return {r["id"]: r for r in self.records() if r["kind"] == "register"}

    def register(self, spec: str, direction: int, target: str, universe: str, proposed_by: str) -> str:
        if direction not in (-1, 1):
            raise ValueError("direction must be fixed to +1 or -1 before evaluation")
        hid = hypothesis_id(spec, direction, target, universe)
        flipped = hypothesis_id(spec, -direction, target, universe)
        known = self.registered()
        if flipped in known:
            raise ValueError(f"same formula already registered with the opposite sign ({flipped}): signs are never flipped")
        if hid not in known:
            self._append({"kind": "register", "id": hid, "spec": spec, "direction": direction, "target": target,
                          "universe": universe, "proposed_by": proposed_by, "holdout_start": HOLDOUT_START})
        return hid

    def record_result(self, hid: str, result: dict) -> None:
        if hid not in self.registered():
            raise KeyError(f"{hid} was never registered: register before evaluating")
        self._append({"kind": "result", "id": hid, **result})

    def family_size(self) -> int:
        """Every registered hypothesis counts, including ones that failed or were never evaluated."""
        return len(self.registered())
