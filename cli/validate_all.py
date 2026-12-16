"""`market-ops validate-all`: run every validation we can, control for multiple testing, write SUMMARY.md and weights.

Everything that touches the network is injectable (loader, getters, store) so the whole run is testable offline."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from validation import manifest
from cli.short_cmds import short_rows
from validation.db_data import db_loader
from validation.doc_events import doc_scorecard
from validation.earnings_study import earnings_study
from validation.filing_events import filing_study
from validation.wiki_pipeline import run_wiki_validation
from validation.market_signals import build_series, load_defs
from validation.multitest import annotate
from validation.pipeline import REPORT_DIR, run_validation
from validation.summary import ic_rows, render
from validation.weights_out import write_generated
from weighting.watchlist import load_watchlist


def _latest_edgar(report_dir: Path) -> list[dict]:
    files = sorted(report_dir.glob("edgar_*.json"))
    return json.loads(files[-1].read_text()) if files else []


def _step(label: str, fn, default):
    """Run one optional source; a failure becomes a line in the summary, not a crashed run."""
    try:
        return fn(), "run"
    except Exception as e:  # network down, rate limit, missing data
        print(f"{label} skipped: {type(e).__name__}: {str(e)[:100]}")
        return default, f"failed: {type(e).__name__}: {str(e)[:100]}"


def validate_all(start: str, end: str, with_news: bool, report_dir: Path = REPORT_DIR, *, store=None, loader=None,
                 fred_get=None, news_get=None, weights_path: Path | None = None, wl=None) -> Path:
    from storage import SqliteStore
    from validation.extended import coverage
    from validation.fred_pipeline import run_fred_validation
    from validation.news_pipeline import month_start, run_news_validation
    from validation.polymarket_pipeline import run_polymarket_validation

    wl = wl or load_watchlist()
    store = store or SqliteStore(use_vec=False)
    loader = loader or db_loader(store)  # prices are fetched once, then served from the database
    us = [e for e in wl.select("US") if e.instrument == "stock" and e.history != "new"]

    extra, extra_note = _step("market signals", lambda: build_series(load_defs(), loader, start, end), {})
    price = run_validation(wl.symbols(), start, end, loader=loader, extra=extra)
    pm, pm_note = _step("polymarket", lambda: run_polymarket_validation(None, "2021-01-01", end, store=store, loader=loader), [])
    if pm_note == "run" and not any(r["folds"] for r in pm):
        pm_note = "run, but no signal had enough folds"
    news, news_note = [], "not run (rate-limited; use `validate-all --with-news` on your own network)"
    if with_news:
        def run_news():
            from ingestion.gdelt import http_getter

            return run_news_validation({e.symbol: e.gdelt_query for e in us if e.gdelt_query}, start, month_start(end),
                                       news_get or http_getter(), loader=loader, store=store)
        news, news_note = _step("news", run_news, [])

    def run_fred():
        from ingestion.fred import http_getter

        return run_fred_validation(fred_get or http_getter(), start, end, [e.symbol for e in us], loader=loader, store=store)
    fred, fred_note = _step("fred", run_fred, [])

    wiki, wiki_note = _step("wikipedia", lambda: run_wiki_validation(store, [e for e in us if e.wiki], start, end, loader), [])
    if wiki_note == "run" and not wiki:
        wiki_note = "no pageviews stored yet: run `feeds-sync`"
    docs, docs_note = _step("documents", lambda: doc_scorecard(store, loader, start, end, wl.markets), [])
    filings, filings_note = _step("filings", lambda: filing_study(store, loader, start, end, wl.markets), {})
    domain_of = {e.symbol: (e.domains[0] if e.domains else "unmapped") for e in wl.entries}
    earn, earn_note = _step("earnings", lambda: earnings_study(store, loader, start, end, wl.markets, domain_of), {})
    if earn_note == "run" and not earn.get("rows"):
        earn_note = "nothing stored: run `events-sync`"
    short, short_note = _step("short interest", lambda: short_rows(store), [])
    if short_note == "run" and not short:
        short_note = "nothing stored: run `short-sync`"
    tests, diag = ic_rows(price, pm, news, wl, fred + short, wiki)
    info = annotate(tests)
    edgar = _latest_edgar(report_dir)
    meta = {"run_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "start": start, "end": end, "news": news_note,
            "fred": fred_note, "short": short_note, "polymarket": pm_note, "wiki": wiki_note, "docs": docs_note, "filings": filings_note, "earnings": earn_note,
            "edgar": ("latest saved report shown" if edgar else "no saved report") +
                     ("" if os.environ.get("MARKET_OPS_SEC_UA") else "; set MARKET_OPS_SEC_UA and run `edgar` to refresh"),
            "extended": coverage(store, [e.symbol for e in us])}
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "SUMMARY.md").write_text(render(tests, diag, info, edgar, meta, docs, filings, earn))
    payload = {"info": info, "tests": tests, "diagnostics": diag, "documents": docs, "filings": filings, "earnings": earn, "meta": meta}
    (report_dir / f"validate_all_{start}_{end}.json").write_text(json.dumps(payload, indent=2, default=str))
    store.save_report(f"validate_all_{start}_{end}", "validate_all", payload)
    (report_dir / f"manifest_{start}_{end}.json").write_text(json.dumps(manifest.build(store, start, end, tests), indent=2))
    gen = write_generated(tests, info, weights_path)
    print(f"{info['n_tests']} tests, {info['n_validated']} validated (expected false positives at p<.05: {info['expected_false_at_p05']})")
    print(f"summary: {report_dir / 'SUMMARY.md'}\nweights: {gen}")
    return report_dir / "SUMMARY.md"
