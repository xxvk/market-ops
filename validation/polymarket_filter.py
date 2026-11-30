"""Per-signal market selection: keep only on-topic markets and fix each market's own direction.

Direction is decided from the question text by rules written in the config beforehand, never
fitted. A market whose direction is -1 is flipped (p -> 1 - p) so every market reads the same way."""
from __future__ import annotations

import re

import pandas as pd


def market_direction(question: str, cfg: dict) -> int:
    base = cfg["direction"]
    for rule in cfg.get("direction_rules", []):
        if re.search(rule["pattern"], question, re.I):
            return rule["direction"]
    return base


def select_markets(histories: dict[str, pd.Series], questions: dict[str, str], cfg: dict) -> dict[str, pd.Series]:
    """Apply `require`/`exclude` regexes (case-insensitive), then orient each kept market."""
    require, exclude = cfg.get("require"), cfg.get("exclude")
    out = {}
    for token, series in histories.items():
        q = questions[token]
        if require and not re.search(require, q, re.I):
            continue
        if exclude and re.search(exclude, q, re.I):
            continue
        out[token] = series if market_direction(q, cfg) > 0 else 1.0 - series
    return out
