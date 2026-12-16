"""8-K event study: do filings of a given item type move a ticker more than normal days?

Direction needs a text/surprise scorer, so this measures reaction MAGNITUDE only. The window is
close(d-1) -> close(d+1) market-adjusted, which is robust to unknown intraday acceptance times."""
from __future__ import annotations

import math

import pandas as pd


def abnormal_2day(px: pd.DataFrame, bench: pd.DataFrame) -> pd.Series:
    """Window ending d+1, starting at close(d-1), indexed by event day d (stock minus benchmark)."""
    s = px["Close"].shift(-1) / px["Close"].shift(1) - 1.0
    b = bench["Close"].reindex(px.index).ffill()
    return s - (b.shift(-1) / b.shift(1) - 1.0)


def event_days(filings: pd.DataFrame, index: pd.DatetimeIndex) -> pd.DataFrame:
    """Map each (filing, item) to the first trading day >= filing date; one row per day and item."""
    rows = []
    for date, items in zip(filings["filing_date"], filings["items"]):
        pos = index.searchsorted(date)
        if pos >= len(index):
            continue
        for item in items or ["none"]:
            rows.append((index[pos], item))
    return pd.DataFrame(rows, columns=["day", "item"]).drop_duplicates()


def _welch(a: pd.Series, b: pd.Series) -> float:
    if len(a) < 2 or len(b) < 2:
        return float("nan")
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return (a.mean() - b.mean()) / se if se > 0 else float("nan")


def reaction_stats(ar: pd.Series, events: pd.DataFrame, min_n: int = 20) -> pd.DataFrame:
    ar = ar.dropna()
    all_days = pd.Index(events["day"].unique())
    near = ar.index.isin(all_days) | ar.index.isin(all_days - pd.Timedelta(days=1))
    base = ar[~near].abs().iloc[::2]  # non-overlapping 2-day windows
    out = []
    for item, grp in events.groupby("item"):
        ev = ar.reindex(grp["day"]).dropna().abs()
        if len(ev) < min_n:
            continue
        out.append(
            {
                "item": item,
                "n": len(ev),
                "mean_abs_ar": ev.mean(),
                "baseline_abs_ar": base.mean(),
                "ratio": ev.mean() / base.mean() if base.mean() > 0 else float("nan"),
                "t_stat": _welch(ev, base),
            }
        )
    cols = ["item", "n", "mean_abs_ar", "baseline_abs_ar", "ratio", "t_stat"]
    return pd.DataFrame(out, columns=cols).sort_values("ratio", ascending=False, ignore_index=True)
