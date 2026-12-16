"""Earnings-surprise event study with a pre-registered SIGN: a positive EPS surprise is followed by a positive
market-adjusted return, a negative one by a negative return. Window close(d-1) -> close(d+1), event day = first session on/after
the announcement instant (exchange local time, after the close counts as the next day), benchmark per market.

Two views per group (all events, each domain, each market): rank IC between surprise_pct and the return (Student t on n-2) and the
hit rate of the sign (exact binomial vs 50 %, zero surprises left out). Both give a p-value; BH-FDR runs across every group that has
enough events. A significantly NEGATIVE result is reported, never flipped into a signal (the sign was fixed before looking).

Read t as a screen: reports of different companies cluster in earnings season, so events are not independent. Estimates and
surprises come from yfinance; they are as reported later, which is fine for an event study of the reaction, but they are not an
input anyone could have used before the announcement."""
from __future__ import annotations

import math

import pandas as pd

from storage.base import Store
from validation.doc_events import DEFAULT_CLOSE, DEFAULT_TZ, event_day
from validation.event_study import abnormal_2day
from validation.multitest import bh_adjust, t_pvalue
from validation.pipeline import Loader
from validation.x_calls import binom_sf
from weighting.watchlist import benchmark_for, market_of


def rank_ic(surprise: pd.Series, ar: pd.Series) -> tuple[float, float, float]:
    """(Spearman IC, t, two-sided p); NaN when there are fewer than 5 events or no variation."""
    n = len(surprise)
    if n < 5 or surprise.nunique() < 2 or ar.nunique() < 2:
        return float("nan"), float("nan"), float("nan")
    ic = float(surprise.rank().corr(ar.rank()))
    t = ic * math.sqrt((n - 2) / max(1e-12, 1 - ic * ic))
    return ic, t, t_pvalue(t, n - 2)


def _row(group: str, key: str, ev: pd.DataFrame) -> dict:
    ic, t, p = rank_ic(ev["surprise"], ev["ar"])
    nz = ev[ev["surprise"] != 0]
    k, n = int(((nz["surprise"] > 0) == (nz["ar"] > 0)).sum()), len(nz)
    up, down = ev[ev["surprise"] > 0]["ar"], ev[ev["surprise"] < 0]["ar"]
    return {"group": group, "key": key, "n": len(ev), "ic": ic, "t": t, "p": p, "hits": k, "n_sign": n,
            "hit_rate": k / n if n else float("nan"), "p_hit": binom_sf(k, n) if n else float("nan"),
            "spread": float(up.mean() - down.mean()) if len(up) and len(down) else float("nan")}


DRIFTS = (5, 20)


def earnings_events(store: Store, loader: Loader, start: str, end: str, markets: dict, domain_of: dict) -> pd.DataFrame:
    """One row per (symbol, event day): surprise, the 2-day reaction `ar`, and the drift AFTER it, `drift5` / `drift20`: the return
    relative to the benchmark from close(d+1) to close(d+1+h). Starting where the reaction window ends keeps the two apart, and
    it is a price one could still have traded at once the surprise was public."""
    rows = store.conn.execute("SELECT symbol, at, surprise_pct FROM earnings WHERE eps_actual IS NOT NULL "
                              "AND surprise_pct IS NOT NULL ORDER BY symbol, at").fetchall()
    out, ar_cache = [], {}
    for symbol, at, surprise in rows:
        if symbol not in ar_cache:
            try:
                px = loader(symbol, start, end)
                bench = loader(benchmark_for(symbol, markets), start, end)
                rel = px["Close"] / bench["Close"].reindex(px.index).ffill()
                ar_cache[symbol] = (px.index, abnormal_2day(px, bench).dropna(), rel)
            except ValueError:
                ar_cache[symbol] = None
        if ar_cache[symbol] is None:
            continue
        index, ar, rel = ar_cache[symbol]
        cfg = markets.get(market_of(symbol), {})
        tz = cfg.get("tz", DEFAULT_TZ[market_of(symbol)])
        close = (cfg.get("sessions") or [f"09:30-{DEFAULT_CLOSE[market_of(symbol)]}"])[-1].split("-")[1]
        day = event_day(at, index, tz, close)
        if day is not None and day in ar.index:
            i = index.get_loc(day)
            drift = {f"drift{h}": float(rel.iloc[i + 1 + h] / rel.iloc[i + 1] - 1) if i + 1 + h < len(rel) else float("nan")
                     for h in DRIFTS}
            out.append({"symbol": symbol, "day": day, "surprise": float(surprise), "ar": float(ar[day]),
                        "domain": domain_of.get(symbol, "unmapped"), "market": market_of(symbol), **drift})
    df = pd.DataFrame(out, columns=["symbol", "day", "surprise", "ar", "domain", "market", *[f"drift{h}" for h in DRIFTS]])
    return df.drop_duplicates(["symbol", "day"])


def earnings_study(store: Store, loader: Loader, start: str, end: str, markets: dict | None = None,
                   domain_of: dict | None = None, min_events: int = 30) -> dict:
    markets, domain_of = markets or {}, domain_of or {}
    ev = earnings_events(store, loader, start, end, markets, domain_of)
    rows = [_row("all", "all", ev)] if len(ev) else []
    for group in ("domain", "market"):
        rows += [_row(group, k, g) for k, g in sorted(ev.groupby(group))] if len(ev) else []
    tested = [r for r in rows if r["n"] >= min_events and r["p"] == r["p"]]
    for field, out in (("p", "fdr_q"), ("p_hit", "fdr_q_hit")):
        for r, q in zip(tested, bh_adjust([r[field] for r in tested])):
            r[out] = q
    for r in rows:
        r.setdefault("fdr_q", float("nan"))
        r.setdefault("fdr_q_hit", float("nan"))
        r["tested"] = r in tested
    return {"rows": rows, "n_events": len(ev), "n_tests": len(tested), "min_events": min_events,
            "n_symbols": int(ev["symbol"].nunique()) if len(ev) else 0}
