"""Full-history backfill of an X account by date-sliced search. A user timeline stops after ~800 posts, but
`x search "from:<handle> since:A until:B"` has no such floor, so we walk the history in short windows, newest first.

Safe to stop and rerun: posts are deduplicated by (source, post id), and a checkpoint moves only past a window that
finished without an error, so a rate limit never leaves a silent hole. A window that returns as many posts as the cap is
split in half and retried, down to one day. Everything stored here is 'late' (first seen long after posting): it can be
explored, never used as a clean forward sample. Needs the `x` session tier (search)."""
from __future__ import annotations

import json
import re
import subprocess
import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable

from ingestion.x_posts import Runner, sync_account
from storage.base import Store

Searcher = Callable[[str, int], tuple[str, int]]  # (query, limit) -> (jsonl stdout, exit code)


def x_search_runner(rate: str = "3s", timeout: float = 900.0) -> Searcher:
    def run(query: str, limit: int) -> tuple[str, int]:
        cmd = ["x", "search", query, "--product", "Latest", "-o", "jsonl", "-n", str(limit), "--rate", rate, "-q"]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.stdout, p.returncode

    return run


def _checkpoint_name(handle: str) -> str:
    return f"x_backfill_{handle.lower()}"


def load_checkpoint(store: Store, handle: str) -> date | None:
    row = store.conn.execute("SELECT payload FROM reports WHERE name=? ORDER BY created_at DESC LIMIT 1", (_checkpoint_name(handle),)).fetchone()
    return date.fromisoformat(json.loads(row[0])["done_down_to"]) if row else None


def save_checkpoint(store: Store, handle: str, day: date) -> None:
    store.save_report(_checkpoint_name(handle), "x_backfill", {"done_down_to": day.isoformat()})


def _window(handle: str, a: date, b: date) -> str:
    return f"from:{handle} since:{a.isoformat()} until:{b.isoformat()}"  # b exclusive


def backfill(store: Store, cfg: dict, search: Searcher, rules: dict, start: date, end: date, days: int = 3,
             cap: int = 400, max_windows: int = 0, now: datetime | None = None, resume: bool = True) -> dict:
    """Walk [start, end) newest-first. Returns counts plus `error` (why it stopped) and `done_down_to`."""
    handle = cfg["handle"].lstrip("@")
    cp = load_checkpoint(store, handle) if resume else None
    top = min(end, cp) if cp else end
    stats = {"account": handle, "windows": 0, "fetched": 0, "added": 0, "splits": 0, "capped_days": [], "error": None,
             "done_down_to": cp or end}
    while top > start and not (max_windows and stats["windows"] >= max_windows):
        span = days
        while True:
            lo = max(start, top - timedelta(days=span))
            runner: Runner = lambda _h, n, a=lo, b=top: search(_window(handle, a, b), n)
            r = sync_account(store, cfg, runner, rules, limit=cap, now=now)
            stats["fetched"] += r["fetched"]
            stats["added"] += r["added"]
            if r["error"]:
                stats["error"] = r["error"]
                return stats  # posts already stored stay (deduped on rerun); the checkpoint does not move
            if r["fetched"] >= cap and span > 1:
                span, stats["splits"] = max(1, span // 2), stats["splits"] + 1
                continue
            if r["fetched"] >= cap:
                stats["capped_days"].append(lo.isoformat())  # a single day above the cap: flagged, not hidden
            break
        top = lo
        stats["windows"] += 1
        stats["done_down_to"] = top
        save_checkpoint(store, handle, top)
    return stats


def wait_seconds(error: str, default: float = 900.0, buffer: float = 20.0, cap: float = 1200.0) -> float:
    """Seconds to sleep before retrying, read from X's own message ('... resets at 15:43:11 (in 12m36s)')."""
    m = re.search(r"\(in (?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?\)", error or "")
    secs = (int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + int(m[3] or 0)) if m and any(m.groups()) else default
    return min(cap, secs + buffer)


def backfill_until_done(store: Store, cfg: dict, search: Searcher, rules: dict, start: date, end: date,
                        max_hours: float = 4.0, sleep: Callable[[float], None] = time.sleep,
                        clock: Callable[[], float] = time.monotonic, log: Callable[[str], None] = print, **kw) -> dict:
    """Run `backfill` again and again, sleeping through X's rate-limit windows, until `start` is reached.

    Gives up (progress stays saved) on: any error that is not a rate limit, `max_hours` of wall time, or three
    rate-limited rounds in a row that moved the checkpoint nowhere (a stuck window or a closed quota)."""
    t0, stuck, last = clock(), 0, None
    while True:
        s = backfill(store, cfg, search, rules, start, end, **kw)
        log(f"  down to {s['done_down_to']}  (+{s['added']} new, {s['fetched']} fetched)")
        if not s["error"]:
            return {**s, "finished": True}
        if "rate limit" not in s["error"].lower():
            return {**s, "finished": False}
        stuck = stuck + 1 if s["done_down_to"] == last else 0
        last = s["done_down_to"]
        wait = wait_seconds(s["error"])
        if stuck >= 3 or (clock() - t0 + wait) > max_hours * 3600:
            return {**s, "finished": False}
        log(f"  rate limited; sleeping {wait / 60:.1f} min")
        sleep(wait)
