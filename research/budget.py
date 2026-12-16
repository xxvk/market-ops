"""Spending guard for paid model calls: official DeepSeek peak hours, and real balance deltas in a ledger.

Prices and hours checked on api-docs.deepseek.com on 2026-12-14: peak 01:00-04:00 and 06:00-10:00 UTC, Monday to
Friday (excluding Chinese public holidays, which this does not know about: it only errs on the cautious side)."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from weighting.model import PRIVATE_DIR

PEAK_HOURS_UTC = ((1, 4), (6, 10))
RUN_CAP_USD, MONTH_CAP_USD = 5.0, 100.0


def is_peak(now: datetime) -> bool:
    now = now.astimezone(timezone.utc)
    return now.weekday() < 5 and any(a <= now.hour < b for a, b in PEAK_HOURS_UTC)


def spend_path() -> Path:
    return PRIVATE_DIR / "research" / "spend.jsonl"


def month_spent(now: datetime, path: Path | None = None) -> float:
    path = path or spend_path()
    if not path.exists():
        return 0.0
    month = now.astimezone(timezone.utc).strftime("%Y-%m")
    return sum(r["usd"] for r in map(json.loads, path.read_text().splitlines()) if r["at"].startswith(month))


def check(now: datetime, allow_peak: bool = False, path: Path | None = None) -> float:
    """Raise if a run must not start; otherwise return the dollars this run may spend."""
    if is_peak(now) and not allow_peak:
        raise RuntimeError("DeepSeek peak hours (twice the price): run later, or pass --allow-peak")
    left = MONTH_CAP_USD - month_spent(now, path)
    if left <= 0.01:
        raise RuntimeError(f"monthly cap of ${MONTH_CAP_USD:.0f} reached")
    return min(RUN_CAP_USD, left)


def record(now: datetime, usd: float, note: str, path: Path | None = None) -> None:
    path = path or spend_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps({"at": now.astimezone(timezone.utc).isoformat(timespec="seconds"), "usd": round(usd, 4), "note": note}) + "\n")


def usd_value(balance_infos: list[dict]) -> float:
    """All currency wallets together. An account can hold only CNY and still list a USD wallet at 0.00, so reading
    "the USD one" reports nothing spent forever. Yuan are converted at 6.5, on the expensive side for the cap."""
    rates = {"USD": 1.0, "CNY": 1 / 6.5}
    unknown = [b["currency"] for b in balance_infos if b["currency"] not in rates and float(b["total_balance"])]
    if unknown or not balance_infos:
        raise RuntimeError(f"cannot value the DeepSeek balance (currencies: {unknown}): refusing to run without a working cap")
    return sum(float(b["total_balance"]) * rates.get(b["currency"], 0) for b in balance_infos)


def balance_usd() -> float:
    """Current DeepSeek balance. The key is read from the environment and only sent to DeepSeek."""
    import requests

    r = requests.get("https://api.deepseek.com/user/balance", timeout=30,
                     headers={"Authorization": f"Bearer {os.environ['DEEPSEEK_API_KEY']}"})
    r.raise_for_status()
    value = usd_value(r.json()["balance_infos"])
    if value <= 0:
        raise RuntimeError("DeepSeek balance reads as zero: the spending cap cannot be checked, not running")
    return value
