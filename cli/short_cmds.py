"""`short-sync` (FINRA short interest into the database) and `short-test` (cross-sectional check)."""
from __future__ import annotations

import json

import pandas as pd

from ingestion import finra, x_symbols
from research import universe
from validation.short_interest import run
from weighting.watchlist import load_watchlist, market_of


def universes(store) -> dict[str, list[str]]:
    """Large index members, and everything else you follow (watchlist and names followed accounts mention)."""
    members = set(json.loads(universe.MEMBERS_PATH.read_text())) if universe.MEMBERS_PATH.exists() else set()
    mine = {e.symbol for e in load_watchlist().entries if e.instrument == "stock"}
    mine |= set(x_symbols.mentioned(store, *x_symbols.load()))
    other = sorted(s for s in mine - members if market_of(s) == "US" and "." not in s)
    return {k: v for k, v in {"US-large": sorted(members), "US-followed-small": other}.items() if v}


def closes_for(store, symbols: list[str]) -> pd.DataFrame:
    """Adjusted closes from the main database, else the research universe one."""
    wide = None
    if universe.DB_PATH.exists():
        from storage import SqliteStore

        wide = SqliteStore(universe.DB_PATH, use_vec=False)
    out = {}
    for s in symbols:
        rows = store.daily(s, True, "2017-12-01", "2100") or (wide.daily(s, True, "2017-12-01", "2100") if wide else [])
        if rows:
            out[s] = pd.Series([r[4] for r in rows], index=pd.to_datetime([r[0] for r in rows]))
    return pd.DataFrame(out).sort_index()


def short_rows(store) -> list[dict]:
    groups = universes(store)
    return run(store, groups, closes_for(store, sorted({s for g in groups.values() for s in g})))


def short_sync() -> None:
    from storage import SqliteStore

    store = SqliteStore(use_vec=False)
    symbols = sorted({s for g in universes(store).values() for s in g})
    r = finra.sync(store, symbols, finra.http_post())
    print(f"short interest: {r['symbols']} symbols, {r['rows']} rows; nothing for {len(r['missing'])}: {', '.join(r['missing'][:15])}")


def short_test() -> None:
    from storage import SqliteStore

    print(f"{'signal':12}{'universe':20}{'periods':>8}{'folds':>6}{'rank IC':>9}{'t':>7}{'p':>8}")
    for r in short_rows(SqliteStore(use_vec=False)):
        print(f"{r['signal']:12}{r['ticker']:20}{r['periods']:>8}{r['folds']:>6}{r['oos_ic']:>+9.4f}{r['t_stat']:>+7.2f}{r['p_value']:>8.3f}")
