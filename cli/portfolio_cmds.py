"""CLI: `exposure` values the private positions at the latest prices and describes them (domains, markets, concentration,
correlated pairs). Amounts are never printed unless --show-values is passed."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from weighting.watchlist import load_watchlist

FX_SYMBOL = {"JPY": "JPY=X", "CNY": "CNY=X", "HKD": "HKD=X", "EUR": "EUR=X", "GBP": "GBP=X"}  # units per 1 USD


def _last(load, symbol: str, start: str, end: str, invert: bool = False) -> tuple[float, str] | None:
    try:
        s = load(symbol, start, end)["Close"].dropna()
    except ValueError:
        return None
    return (1.0 / float(s.iloc[-1]) if invert else float(s.iloc[-1])), str(s.index[-1].date())


def exposure_cmd(threshold: float, show_values: bool = False) -> None:
    from portfolio.holdings import correlated_pairs, currency_of, exposure, load_positions, to_weights
    from storage import SqliteStore
    from validation.db_data import db_loader

    positions, cash, base = load_positions()
    wl = load_watchlist()
    if not positions:
        print("no holdings: add them to private/config/holdings.yaml (example: config/holdings.yaml)")
        return
    load = db_loader(SqliteStore(use_vec=False))
    start, end = (date.today() - timedelta(days=400)).isoformat(), (date.today() + timedelta(days=2)).isoformat()
    prices, asof, closes = {}, [], {}
    for x in positions:
        got = _last(load, x.symbol, start, end)
        if got:
            prices[x.symbol] = got[0]
            asof.append(got[1])
            closes[x.symbol] = load(x.symbol, start, end)["Close"]
    ccy = {x.symbol: currency_of(x.symbol, wl) for x in positions}
    fx = {base: 1.0}
    for c in set(ccy.values()) - {base}:
        got = _last(load, FX_SYMBOL.get(c, f"{c}=X"), start, end)
        if got and base == "USD":
            fx[c] = got[0]
    holdings, total, skipped = to_weights(positions, cash, prices, fx, ccy)
    ex = exposure(holdings, wl, cash / total if total else 0.0)
    pct = lambda d: "  ".join(f"{k} {v:.0%}" for k, v in d.items()) or "-"
    print(f"{ex['n']} holdings, cash {ex['cash']:.0%}, largest {ex['top1']:.0%}, top 3 {ex['top3']:.0%}, HHI {ex['hhi']:.2f}"
          f"   prices as of {min(asof) if asof else '-'}..{max(asof) if asof else '-'}")
    print(f"by domain : {pct(ex['by_domain'])}\nby market : {pct(ex['by_market'])}")
    if show_values:
        print(f"total value {total:,.0f} {base}")
    if skipped:
        print(f"skipped (no price or FX rate): {', '.join(skipped)}")
    if ex["unmapped"]:
        print(f"not in the watchlist (no domain): {', '.join(ex['unmapped'])}")
    pairs = correlated_pairs(pd.DataFrame(closes).tail(250), threshold) if len(closes) > 1 else []
    print(f"pairs with daily-return correlation >= {threshold}: " + ("none" if not pairs else ""))
    for a, b, r in pairs:
        print(f"  {a:8} {b:8} {r:.2f}")
    print("descriptive only: not advice, and never an input to signals or weights.")
