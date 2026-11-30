"""Three-dimensional signal weight: (source, domain, ticker) with recency and corroboration."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"  # public example/default config, tracked in git
PRIVATE_DIR = Path(os.environ.get("MARKET_OPS_PRIVATE_DIR", ROOT / "private"))


def config_path(name: str, config_dir: Path = CONFIG_DIR) -> Path:
    """private/config/<name> (real, gitignored) wins over config/<name> (public example)."""
    override = PRIVATE_DIR / "config" / name
    return override if config_dir == CONFIG_DIR and override.exists() else config_dir / name


def load_validated(config_dir: Path = CONFIG_DIR) -> dict:
    """Read the generated weights file (private/config/weights.generated.yaml). Empty if there is none."""
    path = config_path("weights.generated.yaml", config_dir)
    if not path.exists():
        return {}
    rows = (yaml.safe_load(path.read_text()) or {}).get("validated", [])
    out: dict = {}
    for r in rows:  # several signals of one source on one ticker: keep the strongest prior
        key = (r["source"], r["ticker"])
        out[key] = max(out.get(key, 0.0), float(r["prior"]))
    return out


@dataclass(frozen=True)
class Signal:
    source: str
    domain: str
    ticker: str
    ts: datetime
    score: float  # directional score in [-1, 1]
    event_id: str = ""


@dataclass
class WeightTable:
    sources: dict = field(default_factory=dict)
    tickers: dict = field(default_factory=dict)
    validated: dict = field(default_factory=dict)  # (source, ticker) -> prior from weights.generated.yaml

    @classmethod
    def load(cls, config_dir: Path = CONFIG_DIR) -> "WeightTable":
        sources = yaml.safe_load((config_path("sources.yaml", config_dir)).read_text())["sources"]
        tickers = yaml.safe_load((config_path("tickers.yaml", config_dir)).read_text())["tickers"]
        return cls(sources=sources, tickers=tickers, validated=load_validated(config_dir))

    def base_weight(self, source: str, ticker: str, domain: str) -> float:
        """Validated prior for (source, ticker) if the validation run produced one, else the hand-written
        placeholder source_prior x ticker_sensitivity. Placeholders are never mixed into a validated value."""
        if (source, ticker) in self.validated:
            return self.validated[(source, ticker)]
        return self.source_prior(source, domain) * self.ticker_sensitivity(ticker, domain)

    def source_prior(self, source: str, domain: str) -> float:
        cfg = self.sources[source]
        return cfg.get("domain_prior", {}).get(domain, cfg["prior"])

    def ticker_sensitivity(self, ticker: str, domain: str) -> float:
        return self.tickers[ticker]["sensitivity"].get(domain, 0.0)

    def related_contagion(self, ticker: str, other: str) -> float:
        return self.tickers[ticker].get("related", {}).get(other, 0.0)


def recency_decay(age_seconds: float, half_life_seconds: float = 1800.0) -> float:
    return math.exp(-math.log(2) * max(age_seconds, 0.0) / half_life_seconds)


def corroboration_boost(distinct_sources: int, cap: float = 1.5) -> float:
    return min(1.0 + 0.25 * max(distinct_sources - 1, 0), cap)


def signal_weight(
    table: WeightTable,
    sig: Signal,
    now: datetime,
    distinct_sources: int = 1,
    half_life_seconds: float = 1800.0,
) -> float:
    return (
        table.base_weight(sig.source, sig.ticker, sig.domain)
        * recency_decay((now - sig.ts).total_seconds(), half_life_seconds)
        * corroboration_boost(distinct_sources)
    )
