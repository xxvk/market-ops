# market-ops guide

Detailed usage of every command and design decision. The overview is in the [README](../README.md); open work is in [../TODO](../TODO/TODO-0.1.md); stages are in [../ROADMAP.md](../ROADMAP.md).

## Commands

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
.venv/bin/python -m cli.main run NVDA --domain memory_storage
.venv/bin/python -m cli.main validate NVDA AAPL MU RKLB --start 2018-01-01
.venv/bin/python -m cli.main watchlist --market JP
.venv/bin/python -m cli.main validate --watchlist --market CN
```

`validate` walk-forwards each signal (overnight gap, VIX change) per ticker: it measures rank IC on unseen test windows and suggests a prior only when out-of-sample IC is positive with t >= 3. Reports go to `private/reports/`. 

`edgar` studies 8-K history per item type (2.02 results, 5.02 officer changes, ...): does the ticker move more than on normal days (market-adjusted 2-day window, magnitude only; direction needs a text scorer). SEC requires a declared contact, so set it first:

```bash
export MARKET_OPS_SEC_UA="Your Name you@example.com"
.venv/bin/python -m cli.main edgar NVDA AAPL MU RKLB
```

`news` validates GDELT daily news tone (free, no key, 2017+ timeline mode; one request per 5 s, so a first run takes a few minutes and is then cached). Tone is a coarse, document-level score, so treat results as a baseline, not the final news signal.

```bash
.venv/bin/python -m cli.main news NVDA AAPL MU RKLB
```

`polymarket` tests whether daily changes in prediction-market probabilities (volume-weighted across matching markets, sets defined in `config/polymarket.yaml`) lead next-day returns of a target symbol. The bullish/bearish direction of each set is fixed in the config beforehand, not fitted. Free, no key; history is daily.

```bash
.venv/bin/python -m cli.main polymarket
```

Priors in `config/` are placeholders, not validated values. Validated priors, if any, are written separately by `validate-all` (below).

## Config: public examples vs private real values

`config/*.yaml` are public example defaults. Put your tuned values in `private/config/` (same filenames, gitignored, synced across your machines via iCloud). If a file exists there it overrides the public one; set `MARKET_OPS_PRIVATE_DIR` to relocate the private folder.

## Storage

Default store is one SQLite file (`private/data/market-ops.db`, override with `MARKET_OPS_DB`), stdlib only. Embeddings are optional via `sqlite-vec` (`pip install -e ".[vec]"`); without it everything else still works. The schema in `storage/schema.sql` is D1-compatible, so a Cloudflare D1 store can implement the same `Store` interface. `market-ops db` shows row counts.

Do not open the same db file from two machines at once while iCloud syncs it (WAL mode writes side files); close the app on one machine first.

`polymarket-sync` stores every market matching the queries in `config/polymarket.yaml` (plus daily price history) in the database. It reuses the download cache, so already-fetched data syncs offline; `--refresh` re-downloads search pages and still-open markets. Safe to re-run.

```bash
.venv/bin/python -m cli.main polymarket-sync
```

`polymarket` (validation) now reads from the database by default, so it runs offline and reproduces on any machine that has the db. If the db has no markets for a query it tells you to run `polymarket-sync`. Pass `--online` to fetch from the API/cache instead.

## Watchlist

`config/watchlist.yaml` is a small public example (2 symbols per market); your real list goes in `private/config/watchlist.yaml` (same format, overrides the example). Each entry has a yfinance `symbol`, `market` (US/JP/CN/HK), `domains` tags, `role` (theme/benchmark/hedge), `instrument` (stock/etf), `leverage` and a `history` tier: `full` (>= 1000 trading days), `short` (250-999), `new` (< 250). The `markets:` block records time zone, sessions, benchmark index and exchange quirks (e.g. A-share price limits and T+1).

`market-ops watchlist [--market US] [--domain space]` prints it. `market-ops validate --watchlist [--market JP]` runs the price-based validations over it; symbols too young for walk-forward IC (< 310 days) are never dropped: they get a `profile` row (day-1 move, range, total return, drawdown, volatility) and no IC; symbols with no data get a note. Three signals per symbol: `gap`, `vix` (close-to-close) and `vix_oc` (next-day open-to-close). Outside the US, only `vix_oc` is tradable: US news arrives after the local close, so the close-to-close target already contains the overnight gap. `vix` there is reported but never gets a prior.

## IPO study

`config/ipos.yaml` lists IPOs we track (symbol, listing date, offer price, split factor, greenshoe facts, notes). `market-ops ipo` measures each against its offer price: opening and first-close pop, day-1 intraday move and giveback from the high, returns after 1/2/5/10/20 days (and excess vs the market benchmark), whether and when the price closes below the offer inside the greenshoe window (where the stabilising agent is expected to buy), volume decay, and pooled mean/median across IPOs. It is descriptive: a few IPOs cannot give significance, but each added IPO makes the pattern table better. Offer prices come from news reports, not exchange filings; check before relying on them.

## Intraday collection

`market-ops collect [SYMBOL ...] [--interval 1m] [--all-watchlist [--market US]]` copies intraday bars (pre/post-market included) into the database table `bars_intraday` (UTC timestamps). Without symbols it collects watchlist entries tagged `history: new` plus any IPO from the last 45 days. Yahoo only keeps about 30 days of 1m bars (7 days per request), so run it at least every couple of weeks or older bars are lost for good; re-runs resume from the last stored day and never duplicate. Symbols listed before Yahoo's window are collected from the window start and flagged.

For an IPO, the 1m bars on listing day show the price discovery: the indicative (zero-volume) quotes before the first trade, the first trade's time and price, and the volume of the opening cross.

## validate-all and the weight loop

`market-ops validate-all [--with-news]` runs the price signals over the whole watchlist plus the Polymarket signals (from the database), counts every (signal, ticker) pair as one hypothesis, applies Student-t p-values (df = folds - 1) and Benjamini-Hochberg FDR across all of them, and writes:

- `private/reports/SUMMARY.md`: tests run, strongest rows by |t| (negative ones too), mean IC by signal x market and signal x domain, who was too young, what was not covered;
- `private/reports/validate_all_<start>_<end>.json` and the same payload in the database `reports` table;
- `private/config/weights.generated.yaml`: only rows with positive out-of-sample IC, t >= 3 **and** FDR q < 0.05. An empty list is a normal result.

`WeightTable.load()` reads that file; a validated (source, ticker) prior replaces `source_prior x ticker_sensitivity` for that pair, so a placeholder is never multiplied into a validated number. Signs are fixed in advance: a significantly negative IC is reported but never flipped into a signal. News tone (GDELT) is opt-in because the free API is rate-limited.

## Why not Qlib

The 0.1 plan named Qlib for IC/IR evaluation. The rank IC here is a plain Spearman correlation inside a walk-forward loop, which is a few lines of pandas. Qlib needs its own data format, pins older dependencies and adds nothing for a single-signal IC. A test checks `rank_ic` against a from-scratch numpy Spearman (ties included). Qlib stays an option for 0.4 if factor combination or its backtester becomes useful.

## Lookahead audit

`tests/test_causality.py` removes the data after a cut date and requires every signal (gap, vix, vix_oc, news tone, Polymarket probability change) to be unchanged on every kept day; a deliberately peeking signal is checked to fail. EDGAR is an event study of reaction size (no prediction), uses magnitude only, and emits no prior, so its filing-timestamp timezone does not matter for 0.1.

## More free sources and housekeeping

- **FRED** (`config/fred.yaml`): 10-year yield and high-yield spread changes, used with a one-trading-day lag, tested against US watchlist stocks. Free, no key.
- **Daily prices** are served from the database after the first download (`validation/db_data.py`), so another machine with the same db reproduces results without re-downloading. EDGAR filings and GDELT news are also archived there as they are fetched.
- **Pre/post-market**: Yahoo keeps no history, so run `collect --all-watchlist --market US` every week or two; `validation/extended.py` turns the stored 1m bars into daily pre-market / after-hours features, and `validate-all` reports how far the accumulation is (about 310 days are needed for walk-forward).
- **Polymarket**: `enabled: false` switches a signal off with a written reason; `train`/`test` per signal; `polymarket --also-window 120/30` shows a second window beside the primary result (informational, not counted as tests).
- `python scripts/check_lines.py` enforces the AGENTS.md line rule (warn above 200, fail above 300); CI runs it plus the tests.

- **Benchmarks**: market-adjusted returns use each symbol's own market index (`weighting.watchlist.benchmark_for`: US SPY, JP ^N225, CN 510300.SS as a CSI 300 proxy, HK ^HSI, chosen by the yfinance suffix). The EDGAR study applies this per ticker and records the benchmark in each report row; filings sources for JP/CN/HK (EDINET, cninfo, HKEXnews) are not wired yet.

## Document sources: feeds, archives, Wikipedia

`market-ops feeds-sync [--only NAME] [--skip feeds archives wiki] [--late-hours 30]` collects, into the database:

- **Feeds** (`config/feeds.yaml`, RSS/Atom): SpaceNews, Semiconductor Engineering, 9to5Mac, MacRumors in the public example; your longer list goes in `private/config/feeds.yaml`. Each item is stored as a `documents` row with `known_at` = **when we first saw it**, never the publisher's claimed time. Items first seen more than `--late-hours` after publication are kept as kind `late` and left out of event studies (the market had already reacted). A feed's first sync is therefore almost all `late`; real data arrives with later syncs, so run it at least daily.
- **Archives** (`archives:` in the same file): Federal Register rules by agency (BIS export controls by default). They carry their own publication dates, so they can be scored immediately; `known_at` is the publication morning. Which tickers a rule "affects" is an assumption you write in the config before testing.
- **Wikipedia pageviews** for watchlist entries with `wiki:` set (daily, incremental) into `macro_series`.

Text is mapped to tickers by plain rules only: the watchlist `aliases` and `gdelt_query` names (word boundaries, case-insensitive), US cashtags like `$NVDA`, plus the feed's own `tickers`. `validate-all` then adds a **document scorecard** to SUMMARY.md (per source and ticker: size of the market-adjusted 2-day reaction vs normal days, signed drift, FDR q) and a Wikipedia attention test (log pageviews against their 28-day mean, applied one session later, against the absolute next-day return: the hypothesis is volatility, not direction, so these rows never produce a directional weight).

## Market-wide index signals

`config/market_signals.yaml` defines VIX term structure (VIX/VIX3M), VIX9D/VIX, VVIX and SKEW. Each is the one-day change of an index series, sign fixed in advance (rising stress is bearish), tested against every watchlist symbol: close-to-close in the US, next-day open-to-close elsewhere (suffix `_oc`), for the same reason as `vix_oc`.
