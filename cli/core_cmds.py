"""Core CLI commands: `run` (live pipeline for one ticker), `validate` (historical walk-forward IC), `ipo` (IPO study)."""
from __future__ import annotations

from datetime import datetime

from aggregation.score import aggregate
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
