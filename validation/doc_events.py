"""Scorecard per (document source, ticker): do the stock's market-adjusted 2-day returns around the documents differ
from normal days (size) and from zero (drift)? Same window as the 8-K study, close(d-1) -> close(d+1), so the exact
intraday time of a document does not matter; the event day only needs to be on the right side of the close.

Event day = first session on/after known_at (local time of the ticker's market; after the close counts as next day).
Descriptive on purpose: with a few weeks of forward-collected feeds most rows will say 'collecting'."""
from __future__ import annotations

import math

import pandas as pd

from storage.base import Store
from validation.event_study import abnormal_2day, reaction_stats
from validation.multitest import bh_adjust, t_pvalue
from validation.pipeline import Loader
from weighting.watchlist import benchmark_for, market_of

DEFAULT_TZ = {"US": "America/New_York", "JP": "Asia/Tokyo", "CN": "Asia/Shanghai", "HK": "Asia/Hong_Kong",
              "EU": "Europe/Paris", "SE": "Europe/Stockholm", "UK": "Europe/London", "TW": "Asia/Taipei",
              "AU": "Australia/Sydney", "CA": "America/Toronto"}
DEFAULT_CLOSE = {"US": "16:00", "JP": "15:30", "CN": "15:00", "HK": "16:00", "EU": "17:30", "SE": "17:30", "UK": "16:30",
                 "TW": "13:30", "AU": "16:00", "CA": "16:00"}


def event_day(known_at: str, index: pd.DatetimeIndex, tz: str, close: str) -> pd.Timestamp | None:
    local = pd.Timestamp(known_at).tz_convert(tz).tz_localize(None)
    h, m = (int(x) for x in close.split(":"))
    day = local.normalize() + (pd.Timedelta(days=1) if local.hour * 60 + local.minute >= h * 60 + m else pd.Timedelta(0))
    pos = index.searchsorted(day)
    return index[pos] if pos < len(index) else None


def _signed(ev: pd.Series) -> tuple[float, float, float]:
    n = len(ev)
    sd = ev.std(ddof=1) if n > 1 else float("nan")
    t = ev.mean() / (sd / math.sqrt(n)) if n > 1 and sd > 0 else float("nan")
    return float(ev.mean()), t, t_pvalue(t, n - 1) if t == t else float("nan")


def doc_scorecard(store: Store, loader: Loader, start: str, end: str, markets: dict | None = None, min_n: int = 20,
                  kinds: tuple[str, ...] = ("news", "archive", "tweet")) -> list[dict]:
    markets = markets or {}
    groups: dict[tuple[str, str], list[str]] = {}
    for d in store.documents(kinds):
        if d["source"].startswith("filing:"):  # exchange announcements have their own typed study (filing_events.py)
            continue
        for t in filter(None, (d["tickers"] or "").split(",")):
            groups.setdefault((d["source"], t), []).append(d["known_at"])
    rows, px_cache, ar_cache = [], {}, {}
    for (source, ticker), stamps in sorted(groups.items()):
        row = {"source": source, "ticker": ticker, "n_docs": len(stamps), "n_days": 0, "status": "collecting"}
        try:
            if ticker not in ar_cache:
                px = px_cache.setdefault(ticker, loader(ticker, start, end))
                ar_cache[ticker] = abnormal_2day(px, loader(benchmark_for(ticker, markets), start, end)).dropna()
        except ValueError:
            row["status"] = "no price data"
            rows.append(row)
            continue
        m = market_of(ticker)
        cfg = markets.get(m, {})
        tz, close = cfg.get("tz", DEFAULT_TZ[m]), (cfg.get("sessions") or [f"09:30-{DEFAULT_CLOSE[m]}"])[-1].split("-")[1]
        index = px_cache[ticker].index
        days = sorted({d for d in (event_day(k, index, tz, close) for k in stamps) if d is not None})
        row["n_days"] = len(days)
        ar = ar_cache[ticker]
        if len(days) >= min_n:
            events = pd.DataFrame({"day": days, "item": source})
            stats = reaction_stats(ar, events, min_n)
            if len(stats):
                mean, t, p = _signed(ar.reindex(days).dropna())
                row.update(status="scored", ratio=float(stats.iloc[0]["ratio"]), t_abs=float(stats.iloc[0]["t_stat"]),
                           mean_ar=mean, t_signed=t, p_signed=p)
        rows.append(row)
    scored = [r for r in rows if r["status"] == "scored"]
    for r, q in zip(scored, bh_adjust([r["p_signed"] for r in scored])):
        r["fdr_q_signed"] = q
    return rows
