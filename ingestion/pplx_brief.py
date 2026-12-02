"""Batched, structured daily briefs through Perplexity. One query covers several same-market tickers (1 Pro Search per batch).

The model must answer in a fixed JSON schema so the labels can be *forward-tested* later with the usual protocol (signs fixed
in advance, FDR). Each item is stored as its own 'research' document (source `pplx:brief_item`, `snippet` = the item as JSON),
stamped with the time we asked. They are never read by validation or weights until a hypothesis has been registered."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Iterable

from storage.base import Store

EVENTS = ("earnings", "guidance", "filing", "mna", "regulatory", "product", "analyst", "macro", "legal", "other", "none")
ITEM_SOURCE = "pplx:brief_item"


def batches(entries: list, size: int) -> list[list]:
    """Group by market (so one prompt shares a trading calendar), then chunk."""
    by_market: dict[str, list] = {}
    for e in entries:
        by_market.setdefault(e.market, []).append(e)
    return [g[i:i + size] for g in by_market.values() for i in range(0, len(g), size)]


def build_prompt(template: str, group: list) -> str:
    lines = "\n".join(f"- {e.symbol}: {e.name}" for e in group)
    return template.format(tickers=lines, market=group[0].market, events="|".join(EVENTS))


def parse_items(answer: str, wanted: Iterable[str]) -> tuple[list[dict], list[str]]:
    """Tolerant JSON extraction. Returns (clean items for requested symbols only, symbols that came back missing/invalid)."""
    text = re.sub(r"\[\d+\]", "", answer)  # citation markers like [1]
    m = re.search(r"\[.*\]", text, re.S)
    try:
        raw = json.loads(m.group(0)) if m else []
    except json.JSONDecodeError:
        raw = []
    wanted = list(wanted)
    out: dict[str, dict] = {}
    for it in raw if isinstance(raw, list) else []:
        sym = str(it.get("symbol", "")).strip().upper() if isinstance(it, dict) else ""
        sym = next((w for w in wanted if w.upper() == sym), None)
        if not sym or sym in out:
            continue
        try:
            mat, d = int(it.get("materiality", 0)), int(it.get("direction", 0))
        except (TypeError, ValueError):
            continue
        ev = str(it.get("event_type", "other")).lower()
        out[sym] = {"symbol": sym, "materiality": max(0, min(3, mat)), "direction": max(-1, min(1, d)) if mat else 0,
                    "event_type": ev if ev in EVENTS else "other", "summary": str(it.get("summary", ""))[:300],
                    "sources": [s for s in it.get("sources", []) if isinstance(s, str)][:5]}
    return list(out.values()), [w for w in wanted if w not in out]


def store_items(store: Store, items: list[dict], ts: str, body_path: str | None) -> int:
    import hashlib

    docs = [{"sha256": hashlib.sha256(f"{ITEM_SOURCE}|{i['symbol']}|{ts}".encode()).hexdigest(), "source": ITEM_SOURCE,
             "kind": "research", "url": (i["sources"] or [None])[0], "title": f"{i['symbol']} brief {ts[:10]}",
             "snippet": json.dumps(i, ensure_ascii=False), "published_at": ts, "fetched_at": ts, "known_at": ts,
             "tickers": i["symbol"], "body_path": body_path} for i in items]
    return store.add_documents(docs)


def fresh_symbols(store: Store, now: datetime, min_hours: float) -> set[str]:
    """Symbols that already have a brief item newer than `min_hours`: no point paying for them again."""
    cut = (now - timedelta(hours=min_hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {d["tickers"] for d in store.documents(kinds=("research",), source=ITEM_SOURCE) if (d["known_at"] or "") >= cut}
