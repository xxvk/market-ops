"""CLI: `earnings-study` runs the earnings reaction and post-earnings drift studies on the whole research universe
(S&P 500 + Nasdaq-100 prices from universe.db, plus the watchlist), and compares the watchlist with the rest."""
from __future__ import annotations

from datetime import date, timedelta

from weighting.watchlist import load_watchlist


def earnings_study_cmd(start: str, end: str | None) -> None:
    from research import universe
    from storage import SqliteStore
    from validation.db_data import db_loader
    from validation.earnings_drift import drift_study
    from validation.earnings_study import _row, earnings_events

    store, wl = SqliteStore(use_vec=False), load_watchlist()
    uni_load, main_load = db_loader(SqliteStore(universe.DB_PATH, use_vec=False)), db_loader(store)

    def loader(symbol, a, b):
        try:
            return uni_load(symbol, a, b)
        except ValueError:
            return main_load(symbol, a, b)

    domains = {e.symbol: (e.domains[0] if e.domains else "unmapped") for e in wl.entries}
    mine = {e.symbol for e in wl.entries if e.market == "US" and e.instrument == "stock"}
    ev = earnings_events(store, loader, start, end or (date.today() + timedelta(days=2)).isoformat(), wl.markets,
                         type("D", (dict,), {"get": lambda self, k, d=None: dict.get(self, k, "universe")})(domains))
    if ev.empty:
        print("no earnings events: run `events-sync` (watchlist) or `universe-update` first")
        return
    f = lambda v: "-" if v != v else f"{v:.3f}"
    print(f"{len(ev)} reports, {ev['symbol'].nunique()} names, {start}..{end or 'today'}\n")
    print("reaction (close d-1 -> d+1):")
    for label, sub in (("all", ev), ("watchlist", ev[ev.symbol.isin(mine)]), ("rest of universe", ev[~ev.symbol.isin(mine)])):
        r = _row("g", label, sub)
        print(f"  {label:17} n={r['n']:6}  IC {f(r['ic'])}  t {f(r['t'])}  hit {f(r['hit_rate'])}  beat-minus-miss {r['spread']:+.2%}")
    res = drift_study(ev, {"watchlist": ev.symbol.isin(mine), "rest": ~ev.symbol.isin(mine)})
    print("\ndrift after the reaction (close d+1 -> d+1+h), weekly cross-sections, Newey-West t:")
    print(f"  {'group':10}{'h':>4}{'events':>8}{'weeks':>7}{'IC/week':>9}{'t (NW)':>8}{'FDR q':>8}{'t pooled':>10}{'top-bottom':>12}")
    for r in res["rows"]:
        print(f"  {r['group']:10}{r['horizon']:>4}{r['n']:>8}{r['weeks']:>7}{f(r['ic_week']):>9}{f(r['t_nw']):>8}{f(r['fdr_q']):>8}"
              f"{f(r['t_pooled']):>10}{r['spread']:>+12.2%}")
    store.save_report("earnings_drift", "earnings_drift", res)
    print(f"\n{res['n_tests']} tests, sign fixed positive. Exploratory: nothing is written to the weights.")
