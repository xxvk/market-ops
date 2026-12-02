"""Text -> ticker mapping by plain rules (no models): company names, aliases and cashtags from the watchlist.

Rules live in config (watchlist `aliases` / `gdelt_query`, per-feed `tickers`), so every mapping is auditable."""
from __future__ import annotations

import re
from typing import Iterable

from weighting.watchlist import Entry

_CJK = re.compile(r"[぀-ヿ㐀-鿿]")


def _term_pattern(term: str) -> str:
    esc = re.escape(term.strip())
    return esc if _CJK.search(term) else rf"(?<![A-Za-z0-9]){esc}(?![A-Za-z0-9])"


def build_rules(entries: Iterable[Entry]) -> dict[str, re.Pattern]:
    """symbol -> compiled pattern over its names. US symbols also match a cashtag like $NVDA."""
    rules = {}
    for e in entries:
        terms = {t for t in (*e.aliases, e.gdelt_query) if t and len(t.strip()) >= 3}
        parts = [_term_pattern(t) for t in sorted(terms)]
        if e.market == "US":
            parts.append(rf"\${re.escape(e.symbol)}(?![A-Za-z0-9])")
        if parts:
            rules[e.symbol] = re.compile("|".join(parts), re.IGNORECASE)
    return rules


def tickers_for(text: str, rules: dict[str, re.Pattern], fixed: Iterable[str] = ()) -> list[str]:
    """Tickers named in `text`, plus the feed's fixed tickers (e.g. an Apple-only site maps to AAPL)."""
    hit = {sym for sym, pat in rules.items() if pat.search(text or "")}
    return sorted(hit | set(fixed))
