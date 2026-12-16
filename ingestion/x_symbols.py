"""Turn a cashtag into the symbol that has prices: exchange suffixes, typos, and words that are not stocks."""
from __future__ import annotations

from pathlib import Path

import yaml

from weighting.model import config_path


def load(path: Path | None = None) -> tuple[dict[str, str], set[str]]:
    p = path or config_path("x_symbols.yaml")
    cfg = yaml.safe_load(p.read_text()) if p.exists() else {}
    return dict(cfg.get("aliases") or {}), set(cfg.get("ignore") or [])


def resolve(tag: str, aliases: dict[str, str], ignore: set[str]) -> str | None:
    return None if tag in ignore else aliases.get(tag, tag)


def mentioned(store, aliases: dict[str, str], ignore: set[str]) -> dict[str, int]:
    """symbol -> number of posts naming it, over every collected X post."""
    out: dict[str, int] = {}
    for d in store.documents(kinds=("tweet", "late")):
        if not d["source"].startswith("x:"):
            continue
        for sym in {resolve(t, aliases, ignore) for t in (d["tickers"] or "").split(",") if t} - {None}:
            out[sym] = out.get(sym, 0) + 1
    return out
