"""`events-sync`: earnings and insider trades for the core names and the other US stocks you follow."""
from __future__ import annotations

import time

from research import universe
from weighting.watchlist import load_watchlist


def events_symbols() -> list[str]:
    wl = load_watchlist()
    core, _ = universe.core_symbols(wl)
    mine = {e.symbol for e in wl.entries if e.instrument == "stock" and e.market == "US"}
    return sorted(set(core) | mine)


def events_sync(symbols: list[str] | None = None) -> None:
    from ingestion.company_events import sync_earnings, sync_insiders
    from storage import SqliteStore

    store, symbols = SqliteStore(use_vec=False), symbols or events_symbols()
    totals, failed = [0, 0], []
    for symbol in symbols:
        for i, fn in enumerate((lambda s: sync_earnings(store, s), lambda s: sync_insiders(store, s, universe.http_get))):
            try:
                totals[i] += fn(symbol)
            except Exception as e:  # one refused symbol must not stop the rest
                failed.append(f"{symbol}:{('earnings', 'insiders')[i]} {type(e).__name__}")
        time.sleep(0.5)
    count = lambda t: store.conn.execute(f"SELECT COUNT(*), COUNT(DISTINCT symbol) FROM {t}").fetchone()
    print(f"{len(symbols)} symbols: earnings {count('earnings')[0]} rows ({count('earnings')[1]} names), "
          f"insider trades {count('insider_trades')[0]} rows ({count('insider_trades')[1]} names); new {totals[0]}/{totals[1]}")
    if failed:
        print("failed: " + ", ".join(failed[:15]))
