"""Walk-forward IC of GDELT daily news tone vs next-day return, per ticker."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ingestion.gdelt import CACHE_DIR, Getter, daily_news
from validation.data import load_daily
from validation.pipeline import REPORT_DIR, Loader
from validation.walkforward import suggest_weight, summarize, walk_forward


def news_signals(news: pd.DataFrame, px: pd.DataFrame) -> dict[str, tuple[pd.Series, pd.Series]]:
    """Tone surprise (vs 20d mean) and coverage spike, both known at day-t close; target is t+1 return."""
    tgt = px["Close"].pct_change().shift(-1)
    tone = news["tone"].reindex(px.index)
    vol = news["volume"].reindex(px.index)
    return {
        "news_tone": ((tone - tone.rolling(20).mean()).dropna(), tgt),
        "news_tone_x_volume": (((tone - tone.rolling(20).mean()) * (vol / vol.rolling(20).mean())).dropna(), tgt),
    }


def month_start(end: str) -> str:
    """GDELT answers are cached per date window; cutting news at the 1st of the month keeps the cache valid for a
    month, so repeated runs through the rate limit add up instead of starting over every day."""
    return end[:8] + "01"


def run_news_validation(
    names: dict[str, str],
    start: str,
    end: str,
    get: Getter,
    loader: Loader = load_daily,
    train: int = 250,
    test: int = 60,
    cache_dir: Path = CACHE_DIR,
    store=None,
) -> list[dict]:
    results, failed, streak = [], [], 0

    def fetch(params):
        if streak >= 2:  # the limit is on: stop asking, but cached tickers are still served
            raise RuntimeError("rate limited")
        return get(params)

    for ticker, query in names.items():
        px = loader(ticker, start, end)
        try:
            news = daily_news(query, start, end, fetch, cache_dir)
            streak = 0
        except RuntimeError:
            failed.append(ticker)
            streak += 1
            continue
        if store is not None:
            store.add_news_daily(query, [(d.date().isoformat(), float(r.tone), float(r.volume)) for d, r in news.iterrows()
                                         if r.tone == r.tone])
        for name, (sig, tgt) in news_signals(news, px).items():
            summary = summarize(walk_forward(sig, tgt, train, test))
            results.append(
                {"signal": name, "source": "gdelt_news", "ticker": ticker, **summary,
                 "suggested_prior": suggest_weight(summary)}
            )
    if failed and not results:
        raise RuntimeError(f"GDELT rate limit: none of {len(failed)} tickers could be fetched; retry later")
    if failed:
        print(f"news: {len(failed)} of {len(names)} tickers still missing (rate limit); run again later to add them")
    return results


def save_news_report(results: list[dict], start: str, end: str, report_dir: Path = REPORT_DIR) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"news_{start}_{end}.json"
    path.write_text(json.dumps(results, indent=2, default=float))
    return path
