"""market-ops CLI entry point: parses arguments (cli/parser.py) and dispatches to the command modules."""
from __future__ import annotations

import json
from pathlib import Path

from cli.auto_cmds import autoresearch, qlib_bench
from cli.collect_cmds import collect, watchlist, watchlist_symbols
from cli.core_cmds import ipo, run, validate
from cli.data_cmds import db, edgar, news, pm_sync, polymarket
from cli.earnings_cmds import earnings_study_cmd
from cli.events_cmds import events_sync
from cli.feeds_cmds import feeds_sync
from cli.filings_cmds import filings_sync
from cli.parser import build_parser
from cli.pplx_cmds import pplx_ask, pplx_brief, pplx_usage
from cli.replay_cmds import replay
from cli.mentions_cmds import mentions_update
from cli.short_cmds import short_sync, short_test
from cli.data_status_cmds import data_status
from cli.stooq_cmds import stooq_check
from cli.research_cmds import research_eval, research_export, research_run, universe_update
from cli.portfolio_cmds import exposure_cmd
from cli.update_cmds import update
from cli.validate_all import validate_all
from cli.x_cmds import x_backfill, x_score, x_sync


def main() -> None:
    p = build_parser()
    args = p.parse_args()
    if args.cmd == "filings-sync":
        filings_sync(args.market, args.only, args.days, args.since)
    elif args.cmd == "research-export":
        research_export(args.narrow)
    elif args.cmd == "universe-update":
        universe_update()
    elif args.cmd == "research-run":
        research_run(args.loops, args.allow_peak)
    elif args.cmd == "research-eval":
        research_eval()
    elif args.cmd == "autoresearch":
        autoresearch(args.iterations, args.allow_peak)
    elif args.cmd == "qlib-bench":
        qlib_bench()
    elif args.cmd == "mentions-update":
        mentions_update(args.min_posts)
    elif args.cmd == "events-sync":
        events_sync([x.upper() for x in args.symbols] or None)
    elif args.cmd == "earnings-study":
        earnings_study_cmd(args.start, args.end)
    elif args.cmd == "short-sync":
        short_sync()
    elif args.cmd == "short-test":
        short_test()
    elif args.cmd == "stooq-check":
        stooq_check()
    elif args.cmd == "replay":
        replay(Path(args.manifest))
    elif args.cmd == "update":
        update(tuple(args.skip))
    elif args.cmd == "pplx-usage":
        pplx_usage()
    elif args.cmd == "pplx-ask":
        pplx_ask(args.prompt, args.tickers, args.source, args.model, args.dry_run)
    elif args.cmd == "pplx-brief":
        pplx_brief([x.upper() for x in args.symbols], args.market, args.source, args.dry_run, args.batch_size, args.force)
    elif args.cmd == "feeds-sync":
        feeds_sync(args.only, args.late_hours, tuple(args.skip))
    elif args.cmd == "exposure":
        exposure_cmd(args.corr, args.show_values)
    elif args.cmd == "x-backfill":
        x_backfill(args.account, args.start, args.end, args.days, args.cap, args.rate, args.max_windows, args.fresh, args.loop_hours)
    elif args.cmd == "x-score":
        x_score(args.account, args.start, args.end, args.time_field)
    elif args.cmd == "x-sync":
        x_sync(args.account, args.limit, args.rate, args.late_hours)
    elif args.cmd == "validate-all":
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
    elif args.cmd == "data-status":
        data_status()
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
