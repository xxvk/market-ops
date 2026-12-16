"""IPO event study: what the first days after a listing look like, measured against the offer price.

Descriptive on purpose. A handful of IPOs cannot support significance claims, but every day is kept so
patterns (opening pop, giveback, whether the price breaks the offer inside the greenshoe window,
volume decay) can accumulate as more IPOs are added to config/ipos.yaml."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from validation.data import default_end, load_daily
from validation.pipeline import REPORT_DIR, Loader
from weighting.model import config_path
from weighting.watchlist import load_watchlist

WINDOWS = (1, 2, 5, 10, 20)  # trading days after the first close


def ipo_profile(px: pd.DataFrame, offer: float, bench: pd.Series | None = None, window_days: int = 30) -> dict:
    """Metrics for one IPO. `px` starts on the listing day; `offer` is in the same (split-adjusted) units."""
    first, close, n = px.iloc[0], px["Close"], len(px)
    out = {
        "listing": px.index[0].date().isoformat(), "bars": n, "offer": offer,
        "open_pop": float(first["Open"] / offer - 1),
        "high_pop": float(first["High"] / offer - 1),
        "close_pop": float(first["Close"] / offer - 1),
        "day1_intraday": float(first["Close"] / first["Open"] - 1),
        "day1_from_high": float(first["Close"] / first["High"] - 1),
        "day1_volume": float(first["Volume"]),
    }
    for k in WINDOWS:
        if n > k:
            out[f"ret_d{k}"] = float(close.iloc[k] / close.iloc[0] - 1)
            if bench is not None and px.index[k] in bench.index and px.index[0] in bench.index:
                out[f"excess_d{k}"] = out[f"ret_d{k}"] - float(bench[px.index[k]] / bench[px.index[0]] - 1)
    if n > 5:
        out["volume_d5_over_d1"] = float(px["Volume"].iloc[5] / first["Volume"])
    win = px[px.index <= px.index[0] + pd.Timedelta(days=window_days)]
    below = win["Close"] < offer
    out.update({
        "window_complete": bool(px.index[-1] >= px.index[0] + pd.Timedelta(days=window_days)),
        "window_bars": len(win),
        "days_close_below_offer": int(below.sum()),
        "first_close_below_offer_day": int(np.argmax(below.values)) + 1 if below.any() else None,
        "min_close_vs_offer": float(win["Close"].min() / offer - 1),
        "min_low_vs_offer": float(win["Low"].min() / offer - 1),
        "last_vs_offer": float(close.iloc[-1] / offer - 1),
    })
    daily = close.pct_change().iloc[1:21].dropna()
    if len(daily) >= 3:
        out["vol_first20"] = float(daily.std(ddof=1))
    return out


def run_ipo_study(start_pad_days: int = 0, loader: Loader | None = None, path: Path | None = None,
                  end: str | None = None) -> list[dict]:
    end = end or default_end()
    cfg = yaml.safe_load((path or config_path("ipos.yaml")).read_text())["ipos"]
    markets = load_watchlist().markets
    loader = loader or (lambda s, a, b: load_daily(s, a, b, adjust=False))
    results = []
    for ipo in cfg:
        listing = pd.Timestamp(ipo["listing_date"])
        start = (listing - pd.Timedelta(days=start_pad_days)).date().isoformat()
        px = loader(ipo["symbol"], start, end)
        px = px[px.index >= listing]
        if px.empty:
            results.append({"symbol": ipo["symbol"], "note": "no data on/after listing date"})
            continue
        bench_sym = markets.get(ipo["market"], {}).get("benchmark")
        try:
            bench = loader(bench_sym, start, end)["Close"] if bench_sym else None
        except ValueError:
            bench = None
        offer = ipo["offer_price"] / ipo.get("split_factor", 1)
        gs = ipo.get("greenshoe") or {}
        results.append({"symbol": ipo["symbol"], "market": ipo["market"], "name": ipo["name"],
                        "greenshoe": gs.get("status"),
                        **ipo_profile(px, offer, bench, gs.get("window_days", 30))})
    return results


def pooled(results: list[dict]) -> dict:
    """Mean and median across IPOs for the headline metrics (n shown; treat as descriptive)."""
    keys = ("open_pop", "close_pop", "day1_intraday", "ret_d5", "ret_d20", "min_close_vs_offer", "last_vs_offer")
    out = {}
    for k in keys:
        v = [r[k] for r in results if k in r and not math.isnan(r[k])]
        if v:
            out[k] = {"n": len(v), "mean": float(np.mean(v)), "median": float(np.median(v))}
    return out


def pooled_by_market(results: list[dict]) -> dict:
    """Same as `pooled` per market: STAR-market pops are an order of magnitude larger and would swamp a joint mean."""
    markets = sorted({r["market"] for r in results if "market" in r})
    return {m: pooled([r for r in results if r.get("market") == m]) for m in markets}


def save_ipo_report(results: list[dict], report_dir: Path = REPORT_DIR) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / "ipo_study.json"
    path.write_text(json.dumps({"ipos": results, "pooled": pooled(results), "pooled_by_market": pooled_by_market(results)},
                               indent=2, default=str))
    return path
