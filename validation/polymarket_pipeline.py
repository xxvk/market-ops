"""Does the change in prediction-market probabilities lead next-day returns of a target symbol?"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
import yaml

from ingestion.polymarket import CACHE_DIR, Getter, price_history, search_markets
from storage.base import Store
from validation.polymarket_filter import select_markets
from validation.data import load_daily
from validation.pipeline import REPORT_DIR, Loader
from validation.walkforward import suggest_weight, summarize, walk_forward
from weighting.model import config_path as resolve_config


def probability_signal(histories: dict[str, pd.Series], volumes: dict[str, float], min_volume: float) -> pd.Series:
    """Volume-weighted mean daily change in YES probability across active markets."""
    num: dict[pd.Timestamp, float] = {}
    den: dict[pd.Timestamp, float] = {}
    for token, series in histories.items():
        if volumes[token] < min_volume or len(series) < 5:
            continue
        w = math.log1p(volumes[token])
        for day, dp in series.diff().dropna().items():
            num[day] = num.get(day, 0.0) + w * dp
            den[day] = den.get(day, 0.0) + w
    if not num:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    return pd.Series({d: num[d] / den[d] for d in num}).sort_index()


MarketData = Callable[[str], tuple[dict[str, pd.Series], dict[str, float], dict[str, str]]]


def api_market_data(get: Getter, cache_dir: Path = CACHE_DIR) -> MarketData:
    """Download (or read the JSON cache of) markets for a query."""
    def load(query: str):
        markets = search_markets(query, get, cache_dir=cache_dir)
        return ({t: price_history(t, get, cache_dir) for t in markets["token"]},
                dict(zip(markets["token"], markets["volume"])),
                dict(zip(markets["token"], markets["question"])))
    return load


def store_market_data(store: Store) -> MarketData:
    """Read markets for a query from the database (filled by `polymarket-sync`); no network."""
    def load(query: str):
        markets = store.pm_markets(query)
        if not markets:
            raise LookupError(f"no markets for query {query!r} in the database; run `polymarket-sync` first")
        histories = {}
        for m in markets:
            rows = store.pm_prices(m["token"])
            histories[m["token"]] = pd.Series([p for _, p in rows], index=pd.to_datetime([t for t, _ in rows]), dtype=float)
        return histories, {m["token"]: m["volume"] for m in markets}, {m["token"]: m["question"] for m in markets}
    return load


def run_polymarket_validation(
    get: Getter | None,
    start: str,
    end: str,
    loader: Loader = load_daily,
    config_path: Path | None = None,
    cache_dir: Path = CACHE_DIR,
    store: Store | None = None,
    min_volume: float = 10_000,
    train: int = 250,
    test: int = 60,
) -> list[dict]:
    """Data comes from `store` when given (offline), otherwise from `get`/cache."""
    market_data = store_market_data(store) if store is not None else api_market_data(get, cache_dir)
    results = []
    config_path = config_path or resolve_config("polymarket.yaml")
    for name, cfg in yaml.safe_load(config_path.read_text())["signals"].items():
        if not cfg.get("enabled", True):  # kept in the report so a disabled signal is visible, never silently dropped
            results.append({"signal": name, "source": "polymarket", "target": cfg["target"], "matched": 0, "markets": 0,
                            "used": 0, "signal_days": 0, **summarize(pd.DataFrame()), "suggested_prior": 0.0,
                            "note": f"disabled: {cfg.get('reason', 'no reason given')}", "train": train, "test": test})
            continue
        tr, te = cfg.get("train", train), cfg.get("test", test)  # per-signal window, written in the config up front
        all_hist, volumes, questions = market_data(cfg["query"])
        histories = select_markets(all_hist, questions, cfg)
        used = sum(1 for t, h in histories.items() if volumes[t] >= min_volume and len(h) >= 5)
        sig = probability_signal(histories, volumes, min_volume)
        px = loader(cfg["target"], start, end)
        tgt = px["Close"].pct_change().shift(-1)
        sig = sig[(sig.index >= start) & (sig.index <= end)]
        summary = summarize(walk_forward(sig, tgt, tr, te))
        results.append(
            {"signal": name, "source": "polymarket", "target": cfg["target"], "matched": len(all_hist), "markets": len(histories), "used": used,
             "signal_days": len(sig), **summary, "suggested_prior": suggest_weight(summary),
             "note": "", "train": tr, "test": te}
        )
    return results


def save_polymarket_report(results: list[dict], start: str, end: str, report_dir: Path = REPORT_DIR) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"polymarket_{start}_{end}.json"
    path.write_text(json.dumps(results, indent=2, default=lambda x: float(x) if isinstance(x, np.floating) else str(x)))
    return path
