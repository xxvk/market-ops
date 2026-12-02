"""Perplexity (via the local `pwm` CLI) as a *research aid*, never as a signal.

Answers are stored as documents of kind 'research': the default `Store.documents()` query excludes that kind, so no
validation, scorecard or weight ever reads them. `known_at` is when WE asked (answers cannot be replayed for a past date).
Every call goes through the quota guard in `ingestion/pplx_budget.py`."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from ingestion.pplx_budget import Budget, Runner, run_cmd
from storage.base import Store

SOURCES = {"none", "web", "academic", "social", "finance", "all"}  # no account connectors: they have separate quotas


def build_args(prompt: str, model: str = "sonar", source: str = "web") -> list[str]:
    if source not in SOURCES:
        raise ValueError(f"source must be one of {sorted(SOURCES)}")
    return ["pwm", "ask", prompt, "-m", model, "-s", source, "--json"]


def parse_answer(stdout: str) -> dict:
    d = json.loads(stdout)
    ans = (d.get("answer") or "").strip()
    if not ans:
        raise ValueError("empty answer")
    return {"answer": ans, "citations": [c for c in d.get("citations", []) if isinstance(c, str)]}


def ask_and_store(store: Store, budget: Budget, task: str, prompt: str, *, tickers: str = "", model: str = "sonar",
                  source: str = "web", body_dir: Path | None = None, runner: Runner = run_cmd,
                  now: datetime | None = None) -> dict:
    """One guarded query. Returns {'ok', 'reason', 'doc'?}; the budget is charged only when a query was actually sent."""
    now = now or datetime.now(timezone.utc)
    ts = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    ok, why = budget.allow(now)
    if not ok:
        return {"ok": False, "reason": why}
    p = runner(build_args(prompt, model, source))
    row = {"ts": ts, "task": task, "model": model, "source": source, "tickers": tickers, "ok": False}
    try:
        if p.returncode != 0:
            raise RuntimeError((p.stderr or p.stdout or "pwm failed").strip()[:200])
        res = parse_answer(p.stdout)
    except Exception as e:  # a failed call may still have cost quota: count it against the run
        budget.record({**row, "error": f"{type(e).__name__}: {e}"[:200]})
        return {"ok": False, "reason": f"{type(e).__name__}: {e}"[:200]}
    sha = hashlib.sha256(f"pplx|{task}|{prompt}|{ts}".encode()).hexdigest()
    body_path = None
    if body_dir:
        body_dir.mkdir(parents=True, exist_ok=True)
        f = body_dir / f"{ts.replace(':', '')}_{sha[:8]}.json"
        f.write_text(json.dumps({"prompt": prompt, "model": model, "source": source, **res}, ensure_ascii=False, indent=2))
        body_path = str(f)
    doc = {"sha256": sha, "source": f"pplx:{task}", "kind": "research", "url": (res["citations"] or [None])[0],
           "title": prompt[:120], "snippet": res["answer"][:600], "published_at": ts, "fetched_at": ts, "known_at": ts,
           "tickers": tickers, "body_path": body_path}
    store.add_documents([doc])
    budget.record({**row, "ok": True, "sha": sha[:12], "citations": len(res["citations"])})
    return {"ok": True, "reason": why, "doc": doc, "answer": res["answer"], "citations": res["citations"]}
