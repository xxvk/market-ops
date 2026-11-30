"""market-ops CLI: `run` (live pipeline for one ticker) and `validate` (historical walk-forward IC)."""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from aggregation.score import aggregate
from cli.data_cmds import db, edgar, news, pm_sync, polymarket
from cli.validate_all import validate_all
from cli.collect_cmds import collect, watchlist, watchlist_symbols
from ingestion.yfinance_source import extended_hours_signal, fetch_bars
from weighting.model import Signal, WeightTable


def run(ticker: str, domain: str) -> dict:
    table = WeightTable.load()
    now = datetime.now()
    bars = fetch_bars(ticker)
    signals = [Signal("yfinance_price", domain, ticker, now, extended_hours_signal(bars), "px")]
    return aggregate(table, signals, ticker, now)


def validate(tickers: list[str], start: str, end: str, tag: str = "") -> None:
    from validation.pipeline import run_validation, save_report

    results = run_validation(tickers, start, end)
    print(f"{'ticker':10}{'signal':7}{'days':>6}{'folds':>6}{'oos_ic':>9}{'t':>7}{'hit':>6}{'prior':>7}  note")
    for r in results:
        if r["signal"] == "profile":
            pr = r.get("profile") or {}
            extra = (f"day1 {pr['day1_intraday']:+.1%} range {pr['day1_range']:.1%}, total {pr['total_return']:+.1%}, "
                     f"maxDD {pr['max_drawdown']:.1%}" + (f", vol {pr['ann_vol']:.0%}" if "ann_vol" in pr else "")) if pr else ""
            print(f"{r['ticker']:10}{'profile':7}{r['history_days']:>6}  {extra}  [{r['note']}]")
            continue
        print(
            f"{r['ticker']:10}{r['signal']:7}{r['history_days']:>6}{r['folds']:>6}{r['oos_ic']:>9.3f}"
            f"{r['t_stat']:>7.2f}{r['hit_rate']:>6.2f}{r['suggested_prior']:>7.2f}  {r['note']}"
        )
    print(f"report: {save_report(results, start, end, tag=tag)}")


def ipo() -> None:
    from validation.ipo_study import pooled_by_market, run_ipo_study, save_ipo_report

    res = run_ipo_study()
    cols = ("open_pop", "close_pop", "day1_intraday", "ret_d5", "ret_d20", "min_close_vs_offer", "last_vs_offer")
    print(f"{'symbol':10}{'list':11}{'bars':>5}" + "".join(f"{c:>19}" for c in cols) + "  below-offer")
    f = lambda r, k: f"{r[k]:>+19.1%}" if k in r else f"{'-':>19}"
    for r in res:
        if "note" in r:
            print(f"{r['symbol']:10}{r['note']}")
            continue
        b = r["first_close_below_offer_day"]
        print(f"{r['symbol']:10}{r['listing']:11}{r['bars']:>5}" + "".join(f(r, c) for c in cols)
              + f"  {r['days_close_below_offer']}d in window" + (f", first on day {b}" if b else "")
              + ("" if r["window_complete"] else "  (window open)"))
    for market, stats in pooled_by_market(res).items():
        for k, v in stats.items():
            print(f"  {market} {k:20} n={v['n']:>2} mean {v['mean']:+9.1%} median {v['median']:+9.1%}")
    print(f"report: {save_ipo_report(res)}")


def main() -> None:
    p = argparse.ArgumentParser(prog="market-ops")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("ticker")
    r.add_argument("--domain", default="macro")
    v = sub.add_parser("validate")
    v.add_argument("tickers", nargs="*")
    v.add_argument("--watchlist", action="store_true", help="validate every symbol in the watchlist")
    v.add_argument("--market", help="with --watchlist: only US/JP/CN/HK")
    v.add_argument("--start", default="2018-01-01")
    v.add_argument("--end", default="2026-12-01")
    e = sub.add_parser("edgar")
    e.add_argument("tickers", nargs="+")
    e.add_argument("--start", default="2018-01-01")
    e.add_argument("--end", default="2026-11-01")
    n = sub.add_parser("news")
    n.add_argument("tickers", nargs="+")
    n.add_argument("--start", default="2018-01-01")
    n.add_argument("--end", default="2026-11-01")
    pm = sub.add_parser("polymarket")
    pm.add_argument("--start", default="2021-01-01")
    pm.add_argument("--end", default="2026-11-01")
    pm.add_argument("--also-window", help="also show a second walk-forward window, e.g. 120/30 (informational)")
    pm.add_argument("--online", action="store_true", help="fetch from the API/cache instead of the database")
    sub.add_parser("db")
    sub.add_parser("ipo")
    va = sub.add_parser("validate-all", help="all validations + multiple-testing control + SUMMARY.md + generated weights")
    va.add_argument("--start", default="2018-01-01")
    va.add_argument("--end", default="2026-12-01")
    va.add_argument("--report-dir", help="write reports here instead of private/reports (e.g. to publish a sample)")
    va.add_argument("--with-news", action="store_true", help="also run GDELT news tone (slow, rate-limited)")
    c = sub.add_parser("collect", help="store intraday bars in the database (Yahoo keeps ~30 days of 1m)")
    c.add_argument("symbols", nargs="*")
    c.add_argument("--interval", default="1m")
    c.add_argument("--all-watchlist", action="store_true")
    c.add_argument("--market", help="with --all-watchlist: only US/JP/CN/HK (pre/post-market accumulation: --market US)")
    w = sub.add_parser("watchlist")
    w.add_argument("--market")
    w.add_argument("--domain")
    ps = sub.add_parser("polymarket-sync")
    ps.add_argument("--refresh", action="store_true", help="refetch search pages and open markets")
    args = p.parse_args()
    if args.cmd == "validate-all":
        validate_all(args.start, args.end, args.with_news, *([Path(args.report_dir)] if args.report_dir else []))
    elif args.cmd == "collect":
        collect([x.upper() if x.isalpha() else x for x in args.symbols], args.interval, args.all_watchlist,
                args.market and args.market.upper())
    elif args.cmd == "ipo":
        ipo()
    elif args.cmd == "watchlist":
        watchlist(args.market and args.market.upper(), args.domain)
    elif args.cmd == "polymarket-sync":
        pm_sync(args.refresh)
    elif args.cmd == "db":
        db()
    elif args.cmd == "polymarket":
        polymarket(args.start, args.end, args.online, args.also_window)
    elif args.cmd == "news":
        news([t.upper() for t in args.tickers], args.start, args.end)
    elif args.cmd == "run":
        print(json.dumps(run(args.ticker.upper(), args.domain), indent=2))
    elif args.cmd == "edgar":
        edgar([t.upper() for t in args.tickers], args.start, args.end)
    elif args.watchlist:
        market = args.market and args.market.upper()
        validate(watchlist_symbols(market), args.start, args.end, tag=f"_watchlist{'_' + market if market else ''}")
    elif args.tickers:
        validate([t.upper() for t in args.tickers], args.start, args.end)
    else:
        p.error("validate needs tickers or --watchlist")


if __name__ == "__main__":
    main()
