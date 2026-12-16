"""`mentions-update`: daily prices for names that followed accounts mention and no price list covers yet."""
from __future__ import annotations

import json

from ingestion import x_symbols
from research import universe
from validation.data import default_end
from weighting.watchlist import load_watchlist


def mentions_update(min_posts: int = 1) -> None:
    from storage import SqliteStore

    store = SqliteStore(use_vec=False)
    aliases, ignore = x_symbols.load()
    counts = x_symbols.mentioned(store, aliases, ignore)
    covered = {e.symbol for e in load_watchlist().entries}
    if universe.MEMBERS_PATH.exists():
        covered |= set(json.loads(universe.MEMBERS_PATH.read_text()))
    wanted = sorted(s for s, n in counts.items() if s not in covered and n >= min_posts)
    missing = universe.update_prices(store, wanted, default_end())  # into the main database, where scoring reads
    got = len(wanted) - len(missing)
    weight = sum(counts[s] for s in wanted if s not in missing) / max(1, sum(counts[s] for s in wanted))
    print(f"{len(wanted)} mentioned names outside both lists; prices for {got} ({weight:.0%} of those mentions)")
    if missing:
        print("no data: " + ", ".join(f"{s}({counts[s]})" for s in sorted(missing, key=lambda s: -counts[s])[:25]))
