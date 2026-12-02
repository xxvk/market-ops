"""Load private positions (share counts), value them at the latest prices, and describe the result: exposure by
domain and market, concentration, correlated pairs. Descriptive only: no buy/sell suggestions, no effect on signals."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

from weighting.model import config_path
from weighting.watchlist import Watchlist, market_of


@dataclass(frozen=True)
class Position:
    symbol: str
    shares: float  # long positions only; the weight is derived from prices, never typed in


@dataclass(frozen=True)
class Holding:
    symbol: str
    weight: float  # share of total value (positions + cash), 0 < w <= 1


def load_positions(path: Path | None = None) -> tuple[list[Position], float, str]:
    """(positions, cash, base currency) from private/config/holdings.yaml. Missing file = nothing held.
    `cash` is an amount in the base currency (default USD)."""
    p = path or config_path("holdings.yaml")
    if not p.exists():
        return [], 0.0, "USD"
    cfg = yaml.safe_load(p.read_text()) or {}
    out = [Position(str(r["symbol"]), float(r["shares"])) for r in cfg.get("holdings") or []]
    syms = [x.symbol for x in out]
    if len(set(syms)) != len(syms):
        raise ValueError("duplicate symbols in holdings")
    if any(x.shares <= 0 for x in out) or float(cfg.get("cash", 0) or 0) < 0:
        raise ValueError("shares must be positive (long only) and cash cannot be negative")
    return out, float(cfg.get("cash", 0) or 0), str(cfg.get("base_currency", "USD")).upper()


def to_weights(positions: list[Position], cash: float, prices: dict[str, float], fx: dict[str, float],
               currency_of: dict[str, str]) -> tuple[list[Holding], float, list[str]]:
    """Weights from value = shares x price / fx. `fx[c]` is units of currency c per 1 base unit (base itself: 1).
    Returns (holdings, total value in base currency, symbols skipped for lack of a price or an FX rate)."""
    values, skipped = {}, []
    for x in positions:
        rate = fx.get(currency_of[x.symbol])
        if x.symbol not in prices or not rate:
            skipped.append(x.symbol)
            continue
        values[x.symbol] = x.shares * prices[x.symbol] / rate
    total = sum(values.values()) + cash
    holdings = [Holding(s, v / total) for s, v in values.items()] if total > 0 else []
    return holdings, total, skipped


def currency_of(symbol: str, wl: Watchlist) -> str:
    return (wl.markets.get(market_of(symbol)) or {}).get("currency", "USD")


def exposure(holdings: list[Holding], wl: Watchlist, cash_weight: float = 0.0) -> dict:
    """Weights summed by first domain and by market; symbols the watchlist does not know are listed, not guessed."""
    by_domain: dict[str, float] = {}
    by_market: dict[str, float] = {}
    unmapped = []
    for h in holdings:
        try:
            e = wl.get(h.symbol)
        except StopIteration:
            unmapped.append(h.symbol)
            continue
        dom = e.domains[0] if e.domains else "unmapped"
        by_domain[dom] = by_domain.get(dom, 0.0) + h.weight
        by_market[e.market] = by_market.get(e.market, 0.0) + h.weight
    ws = sorted((h.weight for h in holdings), reverse=True)
    return {"by_domain": dict(sorted(by_domain.items(), key=lambda kv: -kv[1])),
            "by_market": dict(sorted(by_market.items(), key=lambda kv: -kv[1])), "unmapped": unmapped,
            "cash": cash_weight, "top1": ws[0] if ws else 0.0, "top3": sum(ws[:3]),
            "hhi": sum(w * w for w in ws), "n": len(holdings)}


def correlated_pairs(closes: pd.DataFrame, threshold: float = 0.8) -> list[tuple[str, str, float]]:
    """Pairs of holdings whose daily returns move together: they are one bet, not two."""
    c = closes.pct_change().dropna(how="all").corr()
    cols = list(c.columns)
    out = [(a, b, float(c.loc[a, b])) for i, a in enumerate(cols) for b in cols[i + 1:] if c.loc[a, b] >= threshold]
    return sorted(out, key=lambda t: -t[2])
