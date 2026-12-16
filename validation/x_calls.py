"""Hit rate of an X account's directional calls: for each post that names one stock and reads bullish or bearish, was
the stock's market-adjusted 2-day return (close(d-1) -> close(d+1), same window as the 8-K study) on that side?

Honest by construction: direction comes from the fixed rules in config/x_direction.yaml; the benchmark is 50 %; the
shown rate is shrunk toward 50 % (Beta prior) so a 8-for-10 month is not read as 80 %; p-values are exact binomial,
one-sided, and BH-FDR runs across every (domain x month) cell tested. Only the account overall is a family of one.
Exploratory by default: `time_field='published_at'` asks "was she right", which a backfill can answer; 'known_at'
asks "could we have acted", and only forward-collected posts (kind 'tweet') are fair for that."""
from __future__ import annotations

import math
import re

import pandas as pd

from ingestion.x_symbols import load as load_symbols, resolve
from storage.base import Store
from validation.doc_events import DEFAULT_CLOSE, DEFAULT_TZ, event_day
from validation.event_study import abnormal_2day
from validation.multitest import bh_adjust
from validation.pipeline import Loader
from weighting.watchlist import benchmark_for, market_of


def compile_lexicon(cfg: dict) -> dict:
    pat = lambda xs: [re.compile(x, re.IGNORECASE) for x in xs]
    return {"bull": pat(cfg["bullish"]), "bear": pat(cfg["bearish"]), "max_tickers": int(cfg.get("max_tickers", 3))}


def direction(text: str, lex: dict) -> int:
    """+1 bullish, -1 bearish, 0 not scored (no match, or a tie)."""
    bull = sum(len(p.findall(text or "")) for p in lex["bull"])
    bear = sum(len(p.findall(text or "")) for p in lex["bear"])
    return (bull > bear) - (bull < bear)


def binom_sf(k: int, n: int, p: float = 0.5) -> float:
    """P(X >= k) for X ~ Binomial(n, p), exact. Summed in log space, so n in the tens of thousands does not overflow."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    lg = lambda i: math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log(1 - p)
    logs = [lg(i) for i in range(k, n + 1)]
    top = max(logs)
    return min(1.0, math.exp(top) * sum(math.exp(x - top) for x in logs))


def wilson(k: int, n: int, z: float = 1.645) -> tuple[float, float]:
    """90 % Wilson interval for a proportion."""
    if n == 0:
        return float("nan"), float("nan")
    ph = k / n
    mid = (ph + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return mid - half, mid + half


def extract_calls(docs: list[dict], lex: dict, time_field: str = "published_at",
                  symbols: tuple[dict, set] = ({}, set())) -> tuple[list[dict], dict]:
    """One call per (ticker, direction, time) from posts that name <= max_tickers symbols and have a clear direction."""
    calls, skipped = [], {"no_direction": 0, "list_post": 0}
    for d in docs:
        tickers = [t for t in (d["tickers"] or "").split(",") if t]
        if not tickers:
            continue
        if len(tickers) > lex["max_tickers"]:
            skipped["list_post"] += 1
            continue
        sign = direction(d.get("snippet") or d.get("title") or "", lex)
        if sign == 0:
            skipped["no_direction"] += 1
            continue
        named = [resolve(t, *symbols) for t in tickers]  # suffixes and typos fixed, non-stocks dropped
        calls += [{"ticker": t, "sign": sign, "at": d[time_field], "source": d["source"]} for t in named if t]
    return calls, skipped


def score_calls(calls: list[dict], loader: Loader, start: str, end: str, markets: dict, domain_of: dict) -> list[dict]:
    """Attach the outcome to each call. Same ticker, same event day, same direction counts once; contradictory
    calls on one day are dropped (the account hedged, nothing to score)."""
    ar_cache, px_cache, seen, out = {}, {}, {}, []
    for c in calls:
        t = c["ticker"]
        if t not in ar_cache:
            try:
                px_cache[t] = loader(t, start, end)
                ar_cache[t] = abnormal_2day(px_cache[t], loader(benchmark_for(t, markets), start, end)).dropna()
            except ValueError:
                ar_cache[t] = None
        if ar_cache[t] is None:
            continue
        m = market_of(t)
        cfg = markets.get(m, {})
        tz, close = cfg.get("tz", DEFAULT_TZ[m]), (cfg.get("sessions") or [f"09:30-{DEFAULT_CLOSE[m]}"])[-1].split("-")[1]
        day = event_day(c["at"], px_cache[t].index, tz, close)
        if day is None or day not in ar_cache[t].index:
            continue
        seen.setdefault((c["source"], t, day), set()).add(c["sign"])
        c.update(day=day, ar=float(ar_cache[t][day]))
        out.append(c)
    keep, used = [], set()
    for c in out:
        key = (c["source"], c["ticker"], c["day"])
        if len(seen[key]) > 1 or key in used:
            continue
        used.add(key)
        keep.append({**c, "domain": domain_of.get(c["ticker"], "unmapped"), "month": str(c["day"])[:7],
                     "hit": c["sign"] * c["ar"] > 0})
    return keep


def summarize(scored: list[dict], min_calls: int = 5, prior: tuple[float, float] = (5, 5)) -> list[dict]:
    """Overall row, then (domain x month) cells. Cells below `min_calls` are shown, not tested."""
    def row(level, key, items):
        n, k = len(items), sum(i["hit"] for i in items)
        lo, hi = wilson(k, n)
        return {"level": level, "domain": key[0], "month": key[1], "n": n, "hits": k, "raw": k / n if n else float("nan"),
                "shrunk": (k + prior[0]) / (n + prior[0] + prior[1]), "lo90": lo, "hi90": hi,
                "p": binom_sf(k, n) if n >= min_calls else float("nan")}

    cells: dict[tuple[str, str], list[dict]] = {}
    for s in scored:
        cells.setdefault((s["domain"], s["month"]), []).append(s)
    rows = [row("overall", ("all", "all"), scored)] if scored else []
    cell_rows = [row("cell", k, v) for k, v in sorted(cells.items())]
    for r, q in zip(cell_rows, bh_adjust([r["p"] for r in cell_rows])):
        r["fdr_q"] = q
    return rows + cell_rows


def run_x_calls(store: Store, loader: Loader, lex: dict, start: str, end: str, markets: dict, domain_of: dict,
                source: str | None = None, time_field: str = "published_at", min_calls: int = 5,
                prior: tuple[float, float] = (5, 5)) -> dict:
    q = ("SELECT source,title,snippet,published_at,known_at,tickers FROM documents WHERE source LIKE 'x:%' "
         "AND kind IN ('tweet','late')" + (" AND source=?" if source else "") + " ORDER BY known_at")
    keys = ("source", "title", "snippet", "published_at", "known_at", "tickers")
    docs = [dict(zip(keys, r)) for r in store.conn.execute(q, (source,) if source else ())]
    calls, skipped = extract_calls(docs, lex, time_field, load_symbols())
    scored = score_calls(calls, loader, start, end, markets, domain_of)
    return {"posts": len(docs), "calls": len(calls), "scored": len(scored), "skipped": skipped,
            "rows": summarize(scored, min_calls, prior)}
