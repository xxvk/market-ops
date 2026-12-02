"""X posts collector. Reads a public account through the local, read-only `x` CLI (tamnd/x-cli) and stores each post
as a document. It never touches the CLI's login session: whatever tier `x` is configured for is what we get.

Same honesty rules as the RSS collector: `known_at` is when WE first saw a post, never its claimed time; posts seen
more than `late_hours` after posting are stored as kind 'late' (every backfilled post is) and stay out of confirmatory
tests. Cashtags ($NVDA) are kept for every symbol, watchlist or not, plus name/alias matches from the watchlist rules."""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Callable

from ingestion.ticker_rules import tickers_for
from storage.base import Store

Runner = Callable[[str, int], tuple[str, int]]  # (handle, limit) -> (jsonl stdout, exit code)


def x_cli_runner(rate: str = "3s", timeout: float = 600.0) -> Runner:
    """Run `x timeline <handle> -o jsonl`. Spacing requests (--rate) keeps us inside X's per-window quota."""

    def run(handle: str, limit: int) -> tuple[str, int]:
        cmd = ["x", "timeline", handle, "-o", "jsonl", "-n", str(limit), "--rate", rate, "-q"]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.stdout, p.returncode

    return run


def parse_timeline(jsonl: str) -> tuple[list[dict], str | None]:
    """Posts and the first error reason (rate limit, auth) from `x` JSON-lines output. Partial output is kept."""
    posts, error = [], None
    for line in jsonl.splitlines():
        if not line.startswith("{"):
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("kind") == "error":
            error = error or str(d.get("reason", "unknown error"))[:160]
        elif d.get("kind") == "tweet" and d.get("id") and d.get("created_at"):
            posts.append({
                "id": str(d["id"]), "text": d.get("text") or "", "created_at": d["created_at"],
                "url": d.get("url") or "", "is_quote": bool(d.get("is_quote")),
                "cashtags": [c.upper() for c in (d.get("entities") or {}).get("cashtags", [])],
            })
    return posts, error


def _utc(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def sync_account(store: Store, cfg: dict, run: Runner, rules: dict, limit: int = 100,
                 now: datetime | None = None, late_hours: float = 30.0) -> dict:
    now = now or datetime.now(timezone.utc)
    seen_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    handle = cfg["handle"].lstrip("@")
    source = f"x:{handle.lower()}"
    out, code = run(handle, limit)
    posts, error = parse_timeline(out)
    if code != 0 and not error:
        error = f"x exited with code {code}"
    docs, late, quotes, tagged = [], 0, 0, 0
    for p in posts:
        if p["text"].startswith("RT @"):  # a plain retweet is someone else's words
            continue
        is_late = _utc(p["created_at"]) < now - timedelta(hours=late_hours)
        tickers = sorted(set(p["cashtags"]) | set(tickers_for(p["text"], rules, cfg.get("tickers", ()))))
        late += is_late
        quotes += p["is_quote"]
        tagged += bool(tickers)
        flat = " ".join(p["text"].split())
        docs.append({"sha256": hashlib.sha256(f"{source}|{p['id']}".encode()).hexdigest(), "source": source,
                     "kind": "late" if is_late else "tweet", "url": p["url"],
                     "title": ("quote: " if p["is_quote"] else "") + flat[:100], "snippet": flat[:1000],
                     "published_at": p["created_at"], "fetched_at": seen_at, "known_at": seen_at,
                     "tickers": ",".join(tickers)})
    added = store.add_documents(docs)
    return {"account": handle, "fetched": len(posts), "added": added, "late": late, "quotes": quotes,
            "tagged": tagged, "error": error}

