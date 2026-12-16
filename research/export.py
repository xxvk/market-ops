"""Export prices for the proposer: anonymised (S001..), US stocks only, nothing from the sealed holdout on.

Writes what RD-Agent reads: daily_pv.h5 (+ a small debug copy) for factor code, and a Qlib binary folder for its
backtest. The symbol map stays in private/ and is never given to the proposer."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.ledger import HOLDOUT_START
from storage.base import Store
from weighting.watchlist import Watchlist

FIELDS = ["$open", "$close", "$high", "$low", "$volume", "$factor"]
README = """# daily_pv.h5
Daily US stock prices, adjusted. Index: (datetime, instrument). Instruments are anonymous codes.
Columns: $open, $close, $high, $low, $volume, $factor (always 1). Read with pandas.read_hdf("daily_pv.h5", key="data").
"""


def panel(store: Store, wl: Watchlist, start: str = "2018-01-01", end: str = HOLDOUT_START, universe: dict | None = None,
          wide: Store | None = None, core: list[str] = ()) -> tuple[pd.DataFrame, dict]:
    """Without `universe`: the US watchlist. With it: index members (from their 'date added') plus the core names."""
    if universe is None:
        symbols = sorted(e.symbol for e in wl.select("US") if e.instrument == "stock" and e.history != "new")
    else:
        symbols = sorted(set(universe) | set(core))
    frames, mapping = [], {}
    for symbol in symbols:
        since = start
        if universe and symbol not in core:  # core names are yours whenever they joined an index
            since = max(start, universe[symbol].get("added") or start)
        stop = min(end, HOLDOUT_START)  # the holdout is never exported
        rows = (wide.daily(symbol, True, since, stop) if wide else []) or store.daily(symbol, True, since, stop)
        if not rows:
            continue
        code = f"S{len(mapping) + 1:03d}"
        mapping[code] = symbol
        df = pd.DataFrame(rows, columns=["datetime", "$open", "$high", "$low", "$close", "$volume"])
        df["datetime"], df["instrument"], df["$factor"] = pd.to_datetime(df["datetime"]), code, 1.0
        frames.append(df.set_index(["datetime", "instrument"])[FIELDS])
    if not frames:
        raise ValueError("no daily prices in the database: run `market-ops update` first")
    return pd.concat(frames).sort_index(), mapping


def write_qlib(data: pd.DataFrame, root: Path, bench: pd.DataFrame | None = None) -> None:
    """Qlib's file format: calendars/day.txt, instruments/all.txt, features/<code>/<field>.day.bin, where a bin
    is float32 [index of first date in the calendar, value, value, ...]."""
    calendar = sorted(data.index.get_level_values("datetime").unique())
    position = {d: i for i, d in enumerate(calendar)}
    (root / "calendars").mkdir(parents=True, exist_ok=True)
    (root / "instruments").mkdir(exist_ok=True)
    (root / "calendars" / "day.txt").write_text("".join(f"{d.date()}\n" for d in calendar))
    spans = []
    for code, df in data.groupby(level="instrument"):
        df = df.droplevel("instrument")
        full = df.reindex([d for d in calendar if df.index[0] <= d <= df.index[-1]])
        folder = root / "features" / code.lower()
        folder.mkdir(parents=True, exist_ok=True)
        for field in FIELDS:
            values = np.concatenate([[position[df.index[0]]], full[field].to_numpy()]).astype("<f4")
            values.tofile(folder / f"{field[1:]}.day.bin")
        spans.append(f"{code}\t{df.index[0].date()}\t{df.index[-1].date()}\n")
    (root / "instruments" / "all.txt").write_text("".join(spans))
    if bench is not None and len(bench):  # benchmark series as BENCH: readable by the backtest, not tradable (not in all.txt)
        folder = root / "features" / "bench"
        folder.mkdir(parents=True, exist_ok=True)
        full = bench.reindex(calendar).ffill().bfill()
        for field in FIELDS:
            np.concatenate([[0], full[field].to_numpy()]).astype("<f4").tofile(folder / f"{field[1:]}.day.bin")


def export(store: Store, wl: Watchlist, work: Path, map_path: Path, universe: dict | None = None,
           wide: Store | None = None, core: list[str] = ()) -> dict:
    data, mapping = panel(store, wl, universe=universe, wide=wide, core=core)
    debug_codes = sorted(mapping)[:40 if universe else 10]
    for name, frame in (("factor_data", data), ("factor_data_debug", data[data.index.get_level_values("instrument").isin(debug_codes) & (data.index.get_level_values("datetime") >= "2023-01-01")
                                             & (data.index.get_level_values("datetime") < "2025-01-01")])):
        folder = work / name
        folder.mkdir(parents=True, exist_ok=True)
        frame.to_hdf(folder / "daily_pv.h5", key="data")
        (folder / "README.md").write_text(README)
    rows = store.daily("SPY", True, "2018-01-01", HOLDOUT_START)
    bench = pd.DataFrame(rows, columns=["datetime", "$open", "$high", "$low", "$close", "$volume"]).assign(**{"$factor": 1.0})
    bench.index = pd.to_datetime(bench.pop("datetime"))
    write_qlib(data, work / "qlib_data", bench[FIELDS])
    map_path.parent.mkdir(parents=True, exist_ok=True)
    map_path.write_text(json.dumps(mapping, indent=2))
    # which codes are core: used by our evaluator only, never written where the proposer can read it
    core_codes = sorted(code for code, symbol in mapping.items() if symbol in core)
    (map_path.parent / "core_codes.json").write_text(json.dumps(core_codes))
    dates = data.index.get_level_values("datetime")
    return {"symbols": len(mapping), "rows": len(data), "first": str(dates.min().date()), "last": str(dates.max().date())}
