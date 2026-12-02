"""CLI: `filings-sync` pulls exchange announcements for CN (cninfo), HK (HKEXnews) and JP (EDINET, needs a key) into documents."""
from __future__ import annotations

import json
from datetime import date, timedelta

from weighting.watchlist import load_watchlist


def filings_sync(market: str | None, only: str | None, days: int, since: str | None) -> None:
    from ingestion.asia_filings import Http, sync_symbol
    from ingestion.edinet import load_key, sync_days
    from storage import SqliteStore

    end = date.today()
    start = date.fromisoformat(since) if since else end - timedelta(days=days)
    wl, store, http = load_watchlist(), SqliteStore(use_vec=False), Http()
    want = {market.upper()} if market else {"CN", "HK", "JP"}
    entries = [e for e in wl.entries if e.market in want and (not only or e.symbol == only)]
    print(f"window {start} .. {end}")
    for e in (x for x in entries if x.market in ("CN", "HK")):
        try:
            r = sync_symbol(store, http, e.symbol, e.market, start, end)
            print(f"{e.symbol:11}{e.market}  found {r['found']:>4}  added {r['added']:>4}  {r['note']}")
        except Exception as ex:  # one failing stock must not stop the rest
            print(f"{e.symbol:11}{e.market}  ERROR {type(ex).__name__}: {str(ex)[:70]}")
    jp = [e.symbol for e in entries if e.market == "JP"]
    if jp:
        key = load_key()
        if not key:
            print(f"JP: skipped ({len(jp)} symbols): no EDINET key (env MARKET_OPS_EDINET_KEY, Keychain item market-ops-edinet-key, or private/.env)")
        else:
            r = sync_days(store, lambda url, p: json.loads(http.get_text(url, p)), key, jp, start, end)
            print(f"JP edinet: {r['days']} days, found {r['found']}, added {r['added']}")
    n = store.conn.execute("SELECT COUNT(*) FROM documents WHERE source LIKE 'filing:%'").fetchone()[0]
    print(f"filing documents in db: {n}")
