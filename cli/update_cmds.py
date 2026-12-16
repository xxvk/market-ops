"""`market-ops update`: bring every free market-data source up to date in one go. A source that fails is reported
and the rest still run. Not included: x-sync / pplx (their own quotas) and edgar (needs your SEC contact string)."""
from __future__ import annotations

import yaml

from validation.data import default_end
from weighting.model import config_path
from weighting.watchlist import benchmark_for, load_watchlist

START = "2018-01-01"


def price_symbols(wl) -> list[str]:
    """Every symbol validation reads: watchlist, each one's benchmark, VIX and the market-signal indexes."""
    symbols = wl.symbols()
    extra = {benchmark_for(s, wl.markets) for s in symbols} | {"^VIX"}
    defs = yaml.safe_load(config_path("market_signals.yaml").read_text())["signals"]
    extra |= {d[k] for d in defs.values() for k in ("num", "den") if d.get(k)}
    return symbols + sorted(extra - set(symbols))


def update_daily(store, end: str, loader=None, wl=None) -> list[str]:
    """Refetch the whole window (adjusted prices are rewritten by splits and dividends). Returns failed symbols."""
    from validation.db_data import db_loader

    loader = loader or db_loader(store)
    failed = []
    for symbol in price_symbols(wl or load_watchlist()):
        try:
            loader(symbol, START, end)
        except Exception as e:  # one delisted or throttled symbol must not stop the rest
            failed.append(f"{symbol} ({type(e).__name__})")
    return failed


def update_fred(store) -> int:
    from ingestion.fred import http_getter, series

    cfg = yaml.safe_load(config_path("fred.yaml").read_text())["signals"]
    get = http_getter()
    for c in cfg.values():
        series(c["series"], get, refresh=True, store=store)
    return len(cfg)


def latest(store) -> list[tuple[str, str]]:
    q = {"daily bars": "SELECT MAX(date) FROM bars_daily", "1m bars": "SELECT MAX(ts) FROM bars_intraday",
         "FRED DGS10": "SELECT MAX(date) FROM macro_series WHERE series='DGS10'",
         "Wikipedia": "SELECT MAX(date) FROM macro_series WHERE series LIKE 'wiki:%'",
         "documents": "SELECT MAX(fetched_at) FROM documents", "Polymarket": "SELECT MAX(ts) FROM pm_prices"}
    return [(k, store.conn.execute(v).fetchone()[0] or "-") for k, v in q.items()]


def update(skip: tuple[str, ...] = ()) -> None:
    from cli.collect_cmds import collect
    from cli.data_cmds import pm_sync
    from cli.feeds_cmds import feeds_sync
    from cli.events_cmds import events_sync
    from cli.filings_cmds import filings_sync
    from cli.short_cmds import short_sync
    from storage import SqliteStore

    store, end, results = SqliteStore(use_vec=False), default_end(), {}
    steps = {
        "daily": lambda: update_daily(store, end),
        "fred": lambda: update_fred(store),
        "intraday": lambda: collect([], "1m", True, None),
        "feeds": lambda: feeds_sync(None, 30.0, ()),
        "filings": lambda: filings_sync(None, None, 30, None),
        "polymarket": lambda: pm_sync(True),
        "short": short_sync,
        "events": events_sync,
    }
    for name, fn in steps.items():
        if name in skip:
            results[name] = "skipped"
            continue
        print(f"\n=== {name} ===")
        try:
            out = fn()
            results[name] = f"ok, failed symbols: {', '.join(out)}" if name == "daily" and out else "ok"
        except Exception as e:
            results[name] = f"FAILED {type(e).__name__}: {str(e)[:120]}"
    print("\n=== summary ===")
    for name, r in results.items():
        print(f"{name:12}{r}")
    for name, when in latest(store):
        print(f"latest {name:12}{when}")
