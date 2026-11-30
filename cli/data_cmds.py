"""CLI commands that run research pipelines and print their tables: edgar, news, polymarket, polymarket-sync, db."""
from __future__ import annotations

from weighting.model import WeightTable


def edgar(tickers: list[str], start: str, end: str) -> None:
    from ingestion.edgar import http_fetcher
    from validation.edgar_pipeline import run_edgar_study, save_edgar_report

    from storage import SqliteStore

    df = run_edgar_study(tickers, start, end, http_fetcher(), store=SqliteStore(use_vec=False))
    shown = df[df["t_stat"] >= 3]
    print(shown.to_string(index=False, float_format=lambda x: f"{x:.4f}") if len(shown) else "no item type with t >= 3")
    print(f"report: {save_edgar_report(df, start, end)}")


def news(tickers: list[str], start: str, end: str) -> None:
    from ingestion.gdelt import http_getter
    from validation.news_pipeline import run_news_validation, save_news_report

    cfg = WeightTable.load().tickers
    names = {t: cfg[t]["gdelt_query"] for t in tickers}
    from storage import SqliteStore

    results = run_news_validation(names, start, end, http_getter(), store=SqliteStore(use_vec=False))
    print(f"{'ticker':8}{'signal':20}{'folds':>6}{'oos_ic':>9}{'t':>7}{'prior':>7}")
    for r in results:
        print(f"{r['ticker']:8}{r['signal']:20}{r['folds']:>6}{r['oos_ic']:>9.3f}{r['t_stat']:>7.2f}{r['suggested_prior']:>7.2f}")
    print(f"report: {save_news_report(results, start, end)}")


def _pm_table(results: list[dict]) -> None:
    print(f"{'signal':11}{'target':9}{'match':>6}{'kept':>5}{'used':>5}{'days':>6}{'folds':>6}{'oos_ic':>9}{'t':>7}{'prior':>7}  window")
    for r in results:
        print(f"{r['signal']:11}{r['target']:9}{r['matched']:>6}{r['markets']:>5}{r['used']:>5}{r['signal_days']:>6}{r['folds']:>6}"
              f"{r['oos_ic']:>9.3f}{r['t_stat']:>7.2f}{r['suggested_prior']:>7.2f}  {r['train']}/{r['test']}  {r.get('note', '')}")


def polymarket(start: str, end: str, online: bool, also: str | None = None) -> None:
    from storage import SqliteStore
    from validation.polymarket_pipeline import run_polymarket_validation, save_polymarket_report

    def run(**kw):
        if online:
            from ingestion.polymarket import http_getter

            return run_polymarket_validation(http_getter(), start, end, **kw)
        return run_polymarket_validation(None, start, end, store=SqliteStore(use_vec=False), **kw)  # offline, from the database

    results = run()
    _pm_table(results)
    if also:  # window sensitivity: shown beside the primary result, never counted as extra tests or used for priors
        tr, te = (int(x) for x in also.split("/"))
        print(f"\nsensitivity to the walk-forward window ({also}); informational only, not counted as tests:")
        _pm_table(run(train=tr, test=te))
    print(f"report: {save_polymarket_report(results, start, end)}")


def pm_sync(refresh: bool) -> None:
    from ingestion.polymarket import http_getter
    from ingestion.polymarket_sync import sync_all
    from storage import SqliteStore

    store = SqliteStore()
    for query, (n, pts) in sync_all(store, http_getter(), refresh=refresh).items():
        print(f"{query:20}{n:>5} markets{pts:>8} price points")
    print(f"db: {store.path}")


def db() -> None:
    from storage import SqliteStore

    store = SqliteStore()
    print(f"db: {store.path}  (sqlite-vec: {'on' if store.has_vec else 'off'})")
    for k, v in store.stats().items():
        print(f"  {k:15}{v}")
