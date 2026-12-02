# market-ops

[English](README.md) · [中文](README.zh-CN.md) · [Roadmap](ROADMAP.md) · [Guide](docs/GUIDE.md) · [Sources](docs/SOURCES.md) · [Changelog](CHANGELOG.md) · [Handoff](HANDOFF.md)

Research software for **public-information-driven market prediction**: public information spreads through the market and moves prices; each signal is weighted by **(source × domain × ticker)**, and **a weight is only trusted after it survives out-of-sample validation on history**. Stocks first (US, Japan, mainland China, Hong Kong), then futures, crypto and commodities. Free data sources only.

> **Status: 0.1.0rc1.** The weight model, validation and reports are in place. **No signal is validated yet**, so every weight is still a placeholder. This is research code, **not investment advice**, and it places no orders.

## Why it exists

Prices react to information, and sources are not equally credible or equally relevant: a memory-chip story moves a memory maker more than a phone maker, and a regulatory filing is worth more than a tweet. Instead of guessing those weights, market-ops estimates them from history and refuses to use anything that does not hold up:

- walk-forward rank IC (250 train / 60 test days), judged only on unseen windows;
- Student-t p-values and Benjamini-Hochberg FDR across *every* hypothesis tested;
- signs fixed in advance (a significantly negative IC is reported, never flipped into a signal);
- lookahead tests on every predictive signal; a planted-effect end-to-end test.

## Quick start

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev,vec]"
.venv/bin/python -m pytest
.venv/bin/python -m cli.main validate-all      # writes private/reports/SUMMARY.md
```

A sample of what a run produces: [docs/SAMPLE-SUMMARY.md](docs/SAMPLE-SUMMARY.md). Everything is free and keyless; the SEC wants a contact in the User-Agent (`MARKET_OPS_SEC_UA`, see the guide).

## What is inside

| Part | What |
|---|---|
| `weighting/` | `source_prior × ticker_sensitivity × recency × corroboration`; validated priors replace placeholders |
| `validation/` | walk-forward IC, multiple-testing control, event studies (EDGAR 8-K, IPOs), summaries |
| `ingestion/` | yfinance, EDGAR, GDELT, Polymarket, FRED, intraday collector |
| `storage/` | SQLite store with a D1-compatible schema; optional sqlite-vec |
| `aggregation/` | weighted signals → score in [-1, 1] with per-signal contributions |
| `config/` | public example configs (watchlist, sources, tickers, Polymarket, FRED, IPOs) |
| `private/` | **gitignored**: your real configs, database, reports, secrets |

Signals so far: overnight gap, VIX change and VIX term structure / VVIX / SKEW (close-to-close, and next-day open-to-close outside the US), GDELT news tone, Polymarket probability changes, FRED yield and credit-spread changes, 8-K reaction size, Wikipedia attention, document reactions (RSS feeds, Federal Register rules), IPO behaviour against the offer price, pre/post-market (collecting, not testable yet).

## Public examples, private values

`config/` holds example defaults. Your tuned values go in `private/config/` (same file names); a file there overrides the public one. Reports, the database and secrets live under `private/` too and are never committed. Move the private folder with `MARKET_OPS_PRIVATE_DIR`.

## Honest limits

Free data is thin: yfinance is unofficial, Yahoo keeps ~30 days of 1-minute bars, Polymarket history is daily and short, GDELT is rate-limited. The first full run (139 hypotheses) validated nothing; that is the expected outcome of a strict test, not a bug. See [CHANGELOG.md](CHANGELOG.md) for the full list of RC limits.

## Contributing / license

Run `python scripts/check_lines.py` and `pytest` before sending changes; files stay under 300 lines. Apache-2.0, see [LICENSE](LICENSE). Data from third-party sources follows each provider's terms.
