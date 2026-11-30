"""CLI helpers that read the watchlist/IPO config: `watchlist`, `ipo`, `collect`."""
from __future__ import annotations

from datetime import datetime, timedelta

import yaml

from weighting.model import config_path
from weighting.watchlist import load_watchlist


def watchlist(market: str | None, domain: str | None) -> None:
    wl = load_watchlist()
    rows = wl.select(market, domain)
    print(f"{'symbol':11}{'mkt':4}{'history':8}{'role':10}{'domains':22}name")
    for e in rows:
        print(f"{e.symbol:11}{e.market:4}{e.history:8}{e.role:10}{','.join(e.domains):22}{e.name}")
    print(f"{len(rows)} entries: " + ", ".join(f"{m}={len(wl.select(m, domain))}" for m in wl.markets))


def watchlist_symbols(market: str | None) -> list[str]:
    return load_watchlist().symbols(market)


def collect_targets(recent_days: int = 45) -> dict[str, str | None]:
    """symbol -> listing date. Watchlist entries tagged `new`, plus any IPO listed within `recent_days`."""
    ipos = {i["symbol"]: str(i["listing_date"]) for i in yaml.safe_load(config_path("ipos.yaml").read_text())["ipos"]}
    out = {e.symbol: ipos.get(e.symbol) for e in load_watchlist().entries if e.history == "new"}
    cutoff = (datetime.now() - timedelta(days=recent_days)).date().isoformat()
    out.update({s: d for s, d in ipos.items() if d >= cutoff})
    return out


def collect(symbols: list[str], interval: str, all_watchlist: bool, market: str | None = None) -> None:
    from ingestion.intraday import collect as run
    from storage import SqliteStore

    ipos = {i["symbol"]: str(i["listing_date"]) for i in yaml.safe_load(config_path("ipos.yaml").read_text())["ipos"]}
    if symbols:
        targets = {s: ipos.get(s) for s in symbols}
    elif all_watchlist:
        targets = {e.symbol: ipos.get(e.symbol) for e in load_watchlist().select(market)}
    else:
        targets = collect_targets()
    store = SqliteStore(use_vec=False)
    print(f"{'symbol':11}{'fetched':>8}{'added':>7}{'total':>8}  range (UTC)")
    for sym, listing in targets.items():
        try:
            r = run(store, sym, interval, listing)
        except Exception as e:  # one bad symbol must not stop the rest
            print(f"{sym:11}ERROR {type(e).__name__}: {str(e)[:80]}")
            continue
        warn = "  [listing is older than Yahoo's window: early bars are gone]" if r["listing_beyond_yahoo_window"] else ""
        print(f"{sym:11}{r['fetched']:>8}{r['added']:>7}{r['total']:>8}  {r['first']} .. {r['last']}{warn}")
    print(f"db: {store.path}")
