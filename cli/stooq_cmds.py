"""`stooq-check`: compare the hand-downloaded Stooq archives with the prices validation uses."""
from __future__ import annotations

import json

import pandas as pd

from ingestion import stooq
from research import universe
from weighting.watchlist import load_watchlist


def stooq_check() -> None:
    from storage import SqliteStore

    files = stooq.index()
    if not files:
        print(f"no archives in {stooq.FOLDER}\ndownload d_us_txt / d_jp_txt / d_hk_txt from https://stooq.com/db/h/ "
              "in your browser and put the files there")
        return
    stores = [SqliteStore(use_vec=False)]
    if universe.DB_PATH.exists():
        stores.append(SqliteStore(universe.DB_PATH, use_vec=False))
    wanted = set(load_watchlist().symbols())
    if universe.MEMBERS_PATH.exists():
        wanted |= set(json.loads(universe.MEMBERS_PATH.read_text()))
    checked, absent, suspicious, lagging = 0, [], [], []
    for symbol in sorted(wanted):
        entry = stooq.lookup(files, symbol)
        rows = next((r for r in (s.daily(symbol, True, "2018-01-01", "2100") for s in stores) if r), [])
        if not entry or not rows:
            absent += [symbol] if not entry else []
            continue
        ours = pd.Series([r[4] for r in rows], index=pd.to_datetime([r[0] for r in rows]))
        res = stooq.compare(ours, stooq.read(entry)["Close"])
        checked += 1
        if res["theirs_ends"] > res["ours_ends"] + pd.Timedelta(days=3):
            lagging.append((symbol, res["ours_ends"].date(), res["theirs_ends"].date()))
        if res["days"] < 60 or res["bad_share"] > 0.02 or res["stale_ours"] >= 2:
            suspicious.append((symbol, res["days"], res["bad_share"], res["stale_ours"]))
    print(f"{len(files)} series in the archives; compared {checked} symbols; {len(absent)} not in them")
    for symbol, days, bad, stale in sorted(suspicious, key=lambda x: -(x[2] if x[2] == x[2] else 1))[:25]:
        print(f"  check {symbol:10} common days {days:5}  days differing by >1%: {bad:.1%}  stale closes: {stale}")
    if lagging:
        print(f"{len(lagging)} symbols end >3 days earlier in our data than in Stooq (e.g. {lagging[0][0]}: "
              f"{lagging[0][1]} vs {lagging[0][2]}); run `update` for the newest bars")
