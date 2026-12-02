"""Historical validation pipeline: per (source, ticker) walk-forward IC and suggested prior."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

import pandas as pd

from validation.data import load_daily
from validation.market_signals import market_signal
from validation.profile import price_profile
from validation.signals import BUILDERS, gap_signal, vix_oc_signal, vix_signal
from weighting.model import PRIVATE_DIR
from validation.walkforward import suggest_weight, summarize, walk_forward

REPORT_DIR = PRIVATE_DIR / "reports"  # reports name the real watchlist, so they stay out of git; use --report-dir to publish

Loader = Callable[[str, str, str], pd.DataFrame]


def run_validation(
    tickers: list[str],
    start: str,
    end: str,
    loader: Loader = load_daily,
    train: int = 250,
    test: int = 60,
    extra: dict | None = None,
) -> list[dict]:
    """extra: name -> (daily index series, direction) from validation.market_signals; added as one more signal each."""
    vix = loader("^VIX", start, end)
    results = []
    for ticker in tickers:
        try:
            px = loader(ticker, start, end)
        except ValueError:  # nothing in the window (e.g. listed after `end`)
            px = pd.DataFrame()
        days = len(px)
        if days == 0 or days < train + test:  # too young for walk-forward IC: keep what the data does show
            note = "no data" if days == 0 else f"history {days} days < {train + test}: descriptive profile only, no IC"
            summary = summarize(pd.DataFrame())
            results.append({"signal": "profile", "source": "yfinance_price", "ticker": ticker, **summary,
                            "suggested_prior": 0.0, "history_days": days, "note": note,
                            "profile": price_profile(px) if days else None})
            continue
        pairs = {"gap": gap_signal(px), "vix": vix_signal(vix, px), "vix_oc": vix_oc_signal(vix, px)}
        for name, (series, direction) in (extra or {}).items():
            oc = "." in ticker  # non-US: next-day open-to-close only, as for vix_oc
            pairs[name + ("_oc" if oc else "")] = market_signal(series, direction, px, oc)
        note = ""
        for name in pairs:
            summary = summarize(walk_forward(*pairs[name], train, test))
            row_note = note
            prior = suggest_weight(summary)
            if name == "vix" and "." in ticker:  # non-US: close-to-close target is not tradable on this signal
                prior, row_note = 0.0, "non-US: target includes the overnight gap; use vix_oc"
            results.append(
                {
                    "signal": name,
                    "source": BUILDERS.get(name.removesuffix("_oc"), "cboe_vix"),
                    "ticker": ticker,
                    **summary,
                    "suggested_prior": prior,
                    "history_days": days,
                    "note": row_note,
                }
            )
    return results


def save_report(results: list[dict], start: str, end: str, report_dir: Path = REPORT_DIR, tag: str = "") -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"validation{tag}_{start}_{end}.json"
    path.write_text(json.dumps(results, indent=2, default=float))
    return path
