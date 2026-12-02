"""CLI: `x-sync` collects posts of the accounts in config/x_accounts.yaml into the documents table."""
from __future__ import annotations

import shutil

import yaml

from weighting.model import config_path
from weighting.watchlist import load_watchlist


def x_sync(only: str | None, limit: int, rate: str, late_hours: float) -> None:
    from ingestion.ticker_rules import build_rules
    from ingestion.x_posts import sync_account, x_cli_runner
    from storage import SqliteStore

    if not shutil.which("x"):
        print("the `x` CLI is not installed (see docs/SOURCES.md, D9a)")
        return
    accounts = yaml.safe_load(config_path("x_accounts.yaml").read_text()).get("accounts") or []
    if only:
        accounts = [a for a in accounts if a["handle"].lstrip("@").lower() == only.lstrip("@").lower()]
    if not accounts:
        print("no accounts: add them to private/config/x_accounts.yaml (example: config/x_accounts.yaml)")
        return
    rules, store, run = build_rules(load_watchlist().entries), SqliteStore(use_vec=False), x_cli_runner(rate)
    print(f"{'account':22}{'fetched':>8}{'added':>7}{'late':>6}{'quote':>7}{'tagged':>8}")
    for acc in accounts:
        r = sync_account(store, acc, run, rules, limit=limit, late_hours=late_hours)
        print(f"{r['account']:22}{r['fetched']:>8}{r['added']:>7}{r['late']:>6}{r['quotes']:>7}{r['tagged']:>8}")
        if r["error"]:
            print(f"  stopped early: {r['error']}")
    n = store.conn.execute("SELECT COUNT(*) FROM documents WHERE source LIKE 'x:%'").fetchone()[0]
    print(f"x posts in db: {n}  ({store.path})")


def x_score(account: str | None, start: str, end: str, time_field: str) -> None:
    """Hit rate of directional calls by domain x month. Exploratory: reads posts, writes a report row, never weights."""
    from storage import SqliteStore
    from validation.db_data import db_loader
    from validation.x_calls import compile_lexicon, run_x_calls

    cfg = yaml.safe_load(config_path("x_direction.yaml").read_text())
    wl, store = load_watchlist(), SqliteStore(use_vec=False)
    domain_of = {e.symbol: (e.domains[0] if e.domains else "unmapped") for e in wl.entries}
    res = run_x_calls(store, db_loader(store), compile_lexicon(cfg), start, end, wl.markets, domain_of,
                      source=f"x:{account.lstrip('@').lower()}" if account else None, time_field=time_field,
                      min_calls=cfg.get("min_calls_per_cell", 5), prior=(cfg["prior"]["a"], cfg["prior"]["b"]))
    s = res["skipped"]
    print(f"posts {res['posts']}  calls {res['calls']}  scored {res['scored']}  "
          f"(skipped: {s['no_direction']} no direction, {s['list_post']} list posts)  time={time_field}")
    print(f"{'level':8}{'domain':16}{'month':9}{'n':>4}{'hits':>6}{'raw':>7}{'shrunk':>8}{'90% int':>14}{'p':>8}{'fdr_q':>8}")
    f = lambda v: "   -" if v != v else f"{v:.3f}"
    for r in res["rows"]:
        print(f"{r['level']:8}{r['domain']:16}{r['month']:9}{r['n']:>4}{r['hits']:>6}{f(r['raw']):>7}{f(r['shrunk']):>8}"
              f"{f(r['lo90']) + '-' + f(r['hi90']):>14}{f(r['p']):>8}{f(r.get('fdr_q', float('nan'))):>8}")
    store.save_report(f"x_calls_{account or 'all'}", "x_calls", {**res, "time_field": time_field})
    print("exploratory: not written to weights; a rate counts only after it holds on posts collected afterwards.")


def x_backfill(account: str, start: str, end: str | None, days: int, cap: int, rate: str, max_windows: int, fresh: bool, loop_hours: float = 0.0) -> None:
    """Walk an account's whole history by date-sliced search (needs the x session tier). Resumable."""
    from datetime import date, timedelta

    from ingestion.ticker_rules import build_rules
    from ingestion.x_backfill import backfill, backfill_until_done, x_search_runner
    from storage import SqliteStore

    handle = account.lstrip("@")
    cfg = next((a for a in (yaml.safe_load(config_path("x_accounts.yaml").read_text()).get("accounts") or [])
                if a["handle"].lstrip("@").lower() == handle.lower()), {"handle": handle})
    store = SqliteStore(use_vec=False)
    args = (store, cfg, x_search_runner(rate), build_rules(load_watchlist().entries), date.fromisoformat(start),
            date.fromisoformat(end) if end else date.today() + timedelta(days=1))
    if loop_hours:
        s = backfill_until_done(*args, max_hours=loop_hours, days=days, cap=cap, resume=not fresh)
        print("finished" if s["finished"] else "stopped before reaching the start date (progress saved)")
    else:
        s = backfill(*args, days, cap, max_windows, resume=not fresh)
    print(f"{s['account']}: {s['windows']} windows, fetched {s['fetched']}, new {s['added']}, splits {s['splits']}, "
          f"done down to {s['done_down_to']}")
    if s["capped_days"]:
        print(f"  days that hit the cap of {cap} (may be incomplete): {', '.join(s['capped_days'][:10])}")
    if s["error"]:
        print(f"  stopped early: {s['error']}\n  progress is saved; rerun the same command to resume.")
    n = store.conn.execute("SELECT COUNT(*) FROM documents WHERE source=?", (f"x:{handle.lower()}",)).fetchone()[0]
    print(f"x posts of {handle} in db: {n}")
