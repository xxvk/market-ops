"""CLI: `feeds-sync` collects RSS/Atom feeds, archives (Federal Register) and Wikipedia pageviews into the database."""
from __future__ import annotations

import yaml

from weighting.model import config_path
from weighting.watchlist import load_watchlist


def feeds_sync(only: str | None, late_hours: float, skip: tuple[str, ...] = ()) -> None:
    from ingestion.federal_register import sync_archive
    from ingestion.feeds import http_json_getter, http_text_getter, sync_feed
    from ingestion.ticker_rules import build_rules
    from ingestion.wikipedia import sync_title
    from storage import SqliteStore

    cfg = yaml.safe_load(config_path("feeds.yaml").read_text())
    wl = load_watchlist()
    rules, store = build_rules(wl.entries), SqliteStore(use_vec=False)

    def guarded(label, fn):
        try:
            return fn()
        except Exception as e:  # one dead source must not stop the others
            print(f"{label:22}ERROR {type(e).__name__}: {str(e)[:70]}")

    if "feeds" not in skip:
        get = http_text_getter()
        print(f"{'feed':22}{'items':>6}{'added':>7}{'late':>6}")
        for feed in cfg.get("feeds", []):
            if only and feed["name"] != only:
                continue
            r = guarded(feed["name"], lambda: sync_feed(store, feed, get, rules, late_hours=late_hours))
            if r:
                print(f"{r['feed']:22}{r['items']:>6}{r['added']:>7}{r['late']:>6}")
    if "archives" not in skip:
        jget = http_json_getter()
        for arc in cfg.get("archives", []):
            if only and arc["name"] != only:
                continue
            r = guarded(arc["name"], lambda: sync_archive(store, arc, jget, rules))
            if r:
                print(f"archive {r['archive']:14}{r['documents']:>6} documents, {r['added']:>5} new")
    if "wiki" not in skip and not only:
        jget, new, titles = http_json_getter(), 0, [e.wiki for e in wl.entries if e.wiki]
        for t in titles:
            new += guarded(f"wiki:{t}", lambda: sync_title(store, t, jget)) or 0
        print(f"wikipedia: {len(titles)} titles, {new} new daily values")
    n = store.conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    print(f"documents in db: {n}  ({store.path})")
