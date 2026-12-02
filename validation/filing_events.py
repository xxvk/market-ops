"""Exchange-announcement event study (cninfo, HKEXnews, EDINET): do announcements of a given TYPE move the stock more than a
normal day? Magnitude only, like the 8-K study: the direction of an announcement needs a text scorer, so no sign is claimed.

Window close(d-1) -> close(d+1), market-adjusted (benchmark per market); event day = first session on/after known_at in the
exchange's local time (after the close counts as the next day). Two views:
  * pooled: per (source, type), every event's |AR| divided by that ticker's own normal-day mean |AR|; test mean ratio vs 1
    (Student t, BH-FDR across all pooled rows). Events of different tickers on the same day are correlated (earnings season),
    so the t is optimistic: read it as a screen, not proof.
  * by ticker: per (ticker, type) with enough events, same ratio and t.
Baseline = announcement-free sessions of that source. Types announced on >40% of a ticker's sessions, or leaving fewer than
60 announcement-free windows, are set aside as 'dense' (reported, not tested): no normal day is left to compare with."""
from __future__ import annotations

import math

import pandas as pd

from storage.base import Store
from validation.doc_events import DEFAULT_CLOSE, DEFAULT_TZ, event_day
from validation.event_study import abnormal_2day
from validation.multitest import bh_adjust, t_pvalue
from validation.pipeline import Loader
from weighting.watchlist import benchmark_for, market_of


DENSE = 0.40
MIN_BASE = 60  # fewer announcement-free 2-day windows than this and the baseline is not trustworthy


def _baseline(ar: pd.Series, event_days: pd.Index) -> tuple[float, int]:
    """Mean |AR| over non-overlapping 2-day windows on sessions not within a day of any announcement of this source, and the
    number of such windows. (A baseline over ALL sessions was tried: strong events inflate it and make quiet types look
    significantly below 1, so it is not used.)"""
    near = ar.index.isin(event_days) | ar.index.isin(event_days - pd.Timedelta(days=1))
    base = ar[~near].abs().iloc[::2]
    return float(base.mean()) if len(base) else float("nan"), len(base)


def _vol_scaled(ar: pd.Series, event_days: pd.Index) -> pd.Series:
    """|AR| divided by the ticker's own trailing vol (mean |AR| over the 60 sessions ending 3 sessions earlier, so nothing from the
    window itself leaks in), then normalised by its mean on announcement-free sessions. Controls for events that cluster in calm
    or stormy regimes (e.g. buybacks run in quiet spells)."""
    local = ar.abs().shift(3).rolling(60, min_periods=40).mean()
    zl = (ar.abs() / local).replace([float("inf")], float("nan"))
    near = ar.index.isin(event_days) | ar.index.isin(event_days - pd.Timedelta(days=1))
    base = zl[~near].iloc[::2].mean()
    return zl / base if base > 0 else zl * float("nan")


def _test(vals: list[float]) -> tuple[float, float, float]:
    """(mean ratio, t vs 1, two-sided p)."""
    s = pd.Series(vals).dropna()
    n = len(s)
    sd = s.std(ddof=1) if n > 1 else float("nan")
    t = (s.mean() - 1.0) / (sd / math.sqrt(n)) if n > 1 and sd > 0 else float("nan")
    return float(s.mean()), float(t), t_pvalue(t, n - 1) if t == t else float("nan")


def _ticker_events(stamps: list[tuple[str, str]], index: pd.DatetimeIndex, tz: str, close: str) -> pd.DataFrame:
    rows = [(event_day(k, index, tz, close), typ) for k, typ in stamps]
    return pd.DataFrame([r for r in rows if r[0] is not None], columns=["day", "item"]).drop_duplicates()


def filing_study(store: Store, loader: Loader, start: str, end: str, markets: dict | None = None, min_n: int = 20,
                 min_pool: int = 30) -> dict:
    markets = markets or {}
    groups: dict[str, list[tuple[str, str, str]]] = {}
    for d in store.documents(("archive",)):
        if d["source"].startswith("filing:"):
            for t in filter(None, (d["tickers"] or "").split(",")):
                groups.setdefault(t, []).append((d["source"], d["known_at"], d.get("snippet") or "other"))
    z: dict[tuple[str, str], list[float]] = {}
    zv: dict[tuple[str, str], list[float]] = {}
    by_ticker, coverage, dense = [], {}, []
    for ticker, docs in sorted(groups.items()):
        try:
            px = loader(ticker, start, end)
            ar = abnormal_2day(px, loader(benchmark_for(ticker, markets), start, end)).dropna()
        except ValueError:
            coverage[ticker] = "no price data"
            continue
        m = market_of(ticker)
        cfg = markets.get(m, {})
        tz, close = cfg.get("tz", DEFAULT_TZ[m]), (cfg.get("sessions") or [f"09:30-{DEFAULT_CLOSE[m]}"])[-1].split("-")[1]
        coverage[ticker] = len(docs)
        for source in sorted({s for s, _, _ in docs}):
            ev = _ticker_events([(k, typ) for s, k, typ in docs if s == source], px.index, tz, close)
            if ev.empty:
                continue
            base, n_base = _baseline(ar, pd.Index(ev["day"].unique()))
            vs = _vol_scaled(ar, pd.Index(ev["day"].unique()))
            for typ, grp in ev.groupby("item"):
                a = ar.reindex(grp["day"]).dropna().abs()
                if not len(a):
                    continue
                if n_base < MIN_BASE or not base > 0 or len(a) / len(ar) > DENSE:
                    dense.append({"source": source, "ticker": ticker, "type": typ, "share": len(a) / len(ar), "n_base": n_base})
                    continue
                zz = a / base
                z.setdefault((source, typ), []).extend(zz.tolist())
                zv.setdefault((source, typ), []).extend(vs.reindex(grp["day"]).dropna().tolist())
                if len(zz) >= min_n:
                    ratio, t, _ = _test(zz.tolist())
                    by_ticker.append({"source": source, "ticker": ticker, "type": typ, "n": len(zz), "ratio": ratio, "t": t})
    pooled = []
    for key, vals in sorted(z.items()):
        if len(vals) < min_pool:
            continue
        ratio, t, p = _test(vals)
        rv, tv, pv = _test(zv.get(key, []))
        pooled.append({"source": key[0], "type": key[1], "n": len(vals), "ratio": ratio, "t": t, "p": p,
                       "ratio_vol": rv, "t_vol": tv, "p_vol": pv})
    for field, out in (("p", "fdr_q"), ("p_vol", "fdr_q_vol")):
        for r, q in zip(pooled, bh_adjust([r[field] for r in pooled])):
            r[out] = q
    pooled.sort(key=lambda r: (r["fdr_q"] if r["fdr_q"] == r["fdr_q"] else 9, -r["ratio"]))
    return {"pooled": pooled, "by_ticker": sorted(by_ticker, key=lambda r: -abs(r["t"])), "coverage": coverage,
            "dense": dense, "n_tests": len(pooled)}
