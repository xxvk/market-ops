"""Watchlist: the universe of symbols we track, per market, with domain tags.

Identity and tags only. Weights live in tickers.yaml and stay 0 until validated.
Real list: private/config/watchlist.yaml; config/watchlist.yaml is the public example."""
from __future__ import annotations

from dataclasses import dataclass, field

import yaml

from weighting.model import config_path

SUFFIX = {"US": (), "JP": (".T",), "CN": (".SS", ".SZ"), "HK": (".HK",),
          # markets that only turn up in posts of followed accounts
          "EU": (".PA", ".DE", ".MI", ".AS"), "SE": (".ST",), "UK": (".L",), "TW": (".TW", ".TWO"), "AU": (".AX",), "CA": (".TO", ".V")}
HISTORY = ("full", "short", "new")
INSTRUMENTS = ("stock", "etf")


# Fallback when the watchlist file has no `markets:` block; the file's own values win.
DEFAULT_BENCHMARK = {"US": "SPY", "JP": "^N225", "CN": "510300.SS", "HK": "^HSI", "EU": "^STOXX50E", "SE": "^OMX",
                     "UK": "^FTSE", "TW": "^TWII", "AU": "^AXJO", "CA": "^GSPTSE"}


def market_of(symbol: str) -> str:
    """Market from the yfinance suffix (.T / .SS / .SZ / .HK); anything else is treated as US."""
    for market, suffixes in SUFFIX.items():
        if suffixes and symbol.upper().endswith(tuple(x.upper() for x in suffixes)):
            return market
    return "US"


def benchmark_for(symbol: str, markets: dict | None = None) -> str:
    """Index used to market-adjust a symbol's returns: its own market's benchmark, never SPY for a non-US name."""
    market = market_of(symbol)
    if markets is None:
        try:
            markets = load_watchlist().markets
        except (FileNotFoundError, KeyError):
            markets = {}
    return (markets.get(market) or {}).get("benchmark") or DEFAULT_BENCHMARK[market]


def history_tier(days: int) -> str:
    """full >= 1000 trading days, short 250-999, new < 250 (too short for the 250/60 walk-forward)."""
    return "full" if days >= 1000 else "short" if days >= 250 else "new"


@dataclass(frozen=True)
class Entry:
    symbol: str  # yfinance symbol
    market: str
    name: str
    domains: tuple[str, ...]
    role: str = "theme"  # theme | benchmark | hedge
    instrument: str = "stock"
    leverage: float = 1.0
    history: str = "full"
    gdelt_query: str = ""
    filings: str = "none"  # sec_edgar for US stocks; EDINET / cninfo / HKEXnews not wired yet
    aliases: tuple[str, ...] = ()  # extra names a headline may use for this company (text -> ticker rules)
    wiki: str = ""  # English Wikipedia article title for pageview attention


@dataclass
class Watchlist:
    markets: dict = field(default_factory=dict)
    entries: list[Entry] = field(default_factory=list)

    def select(self, market: str | None = None, domain: str | None = None, role: str | None = None) -> list[Entry]:
        return [e for e in self.entries
                if (market is None or e.market == market.upper())
                and (domain is None or domain in e.domains)
                and (role is None or e.role == role)]

    def symbols(self, market: str | None = None) -> list[str]:
        return [e.symbol for e in self.select(market)]

    def get(self, symbol: str) -> Entry:
        return next(e for e in self.entries if e.symbol == symbol)


def _entry(raw: dict, markets: dict) -> Entry:
    e = Entry(**{**raw, "domains": tuple(raw.get("domains", ())), "aliases": tuple(raw.get("aliases", ()))})
    if e.market not in markets or e.market not in SUFFIX:
        raise ValueError(f"{e.symbol}: unknown market {e.market!r}")
    if SUFFIX[e.market] and not e.symbol.endswith(SUFFIX[e.market]):
        raise ValueError(f"{e.symbol}: {e.market} symbols must end with {SUFFIX[e.market]}")
    if e.market == "US" and "." in e.symbol:
        raise ValueError(f"{e.symbol}: US symbols have no suffix")
    if e.history not in HISTORY or e.instrument not in INSTRUMENTS:
        raise ValueError(f"{e.symbol}: bad history/instrument")
    return e


def load_watchlist(path=None) -> Watchlist:
    cfg = yaml.safe_load((path or config_path("watchlist.yaml")).read_text())
    markets = cfg["markets"]
    entries = [_entry(r, markets) for r in cfg["watchlist"]]
    dup = {s for s in (e.symbol for e in entries) if sum(x.symbol == s for x in entries) > 1}
    if dup:
        raise ValueError(f"duplicate symbols: {sorted(dup)}")
    return Watchlist(markets, entries)
