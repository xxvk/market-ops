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

## Updating data, reproducing a run

`market-ops update [--skip ...]` refreshes daily bars (window end = today UTC, so an unfinished session is never stored), FRED, 1m bars, feeds, filings and Polymarket, and prints the newest date per source. `validate-all` writes a manifest next to its report; `market-ops replay <manifest>` reruns from the database only and names whatever differs (code, configs, data, result).

## Auto research (RD-Agent, native macOS)

1. `research-export`: anonymised US prices (S001..), nothing from the sealed holdout (2026-12-15 on) -> `~/.cache/market-ops/work` (outside iCloud). The symbol map stays in `private/research/`.
2. `research-run [--loops N]`: RD-Agent `fin_factor` in conda (`rdagent`, backtest env `rdagent4qlib`), DeepSeek `deepseek-flash`, local embeddings through Ollama `bge-m3`. Refuses DeepSeek peak hours; stops at $5 a run and $100 a month (balance checked every 30 s). Needs `DEEPSEEK_API_KEY` in the shell.
3. `research-eval`: our evaluator, not RD-Agent's backtest: lookahead check by truncating the data, daily cross-sectional rank IC over 60-day windows, sign read from the warm-up only, Bonferroni over the ledger's family size. Results go to `private/research/ledger.jsonl`.

Generated factor code runs through `research/rdagent/sandbox-python` (macOS `sandbox-exec`: no network, home directory unreadable except the workspace, clean environment, no keychain).

Setup on a new Mac: `brew install --cask miniforge && brew install coreutils libomp`; clone RD-Agent at commit `484776c` to `~/.cache/market-ops/RD-Agent`; `conda create -n rdagent python=3.11` + `pip install -e .`; `conda create -n rdagent4qlib python=3.10` + qlib commit `2fb9380b` + `catboost xgboost tables torch`; run the two installs one after the other (parallel installs corrupt conda's cache); Ollama with `bge-m3`. In the `rdagent` env pin `pip install 'pandas<3'` (RD-Agent's pandarallel does not support pandas 3). `MLFLOW_ALLOW_FILE_STORE=true` is set by `research-run`: newer MLflow otherwise fails the backtest step. A DeepSeek account topped up in CNY still lists a USD wallet at 0.00; the spend guard adds up all wallets.

## Our own autoresearch loop

`autoresearch [--iterations N]`: DeepSeek writes one factor script at a time; the sandbox runs it; our evaluator scores it on the **development window (before 2024)**, which is all the proposer ever sees. The best three dev survivors (t >= 2) are run once on the **confirmation window (2024 on)** and judged with the ledger's family size; those results are never fed back. Confirmed or not, their code is kept in `private/research/factors/`. Same spend guard as `research-run`. RD-Agent remains a second proposer (`research-run` + `research-eval`); its own backtest is not used to accept anything.

Note that the confirmation window is spent a little each time: after many runs it is no longer fresh, and only data after 2026-12-15 is truly unseen.

## Research universe and core names

`universe-update` fetches the S&P 500 (with each company's date added) and Nasdaq-100 members and their daily prices into `private/data/universe.db` (synced by iCloud, not committed, about 100 MB). `research-export` then uses members plus the **core** names (your holdings in `private/config/holdings.yaml`; the US watchlist while that is empty); `--narrow` keeps only the watchlist. The large universe is for finding factors; confirmation also prints `core ic`, the same factor on your core names only (informational: too few names to decide anything). The proposer never learns which codes are core. Survivorship: today's members only, so results are optimistic.

Posts of a followed account are scored on the names they mention, not on this universe.

## Stooq archives (hand-downloaded)

Stooq's bulk daily archives (`d_us_txt`, `d_jp_txt`, `d_hk_txt` at https://stooq.com/db/h/) sit behind a browser check, so download them yourself and drop the zips into `private/data/stooq/` (gitignored, synced by iCloud). `market-ops stooq-check` reads them in place and compares daily returns with our prices; it reports symbols that disagree on more than 2 % of days. Kept apart from validation data (different adjustment). Unpacked folders work too: keep the `daily/`, `hourly/` and `5 min/` folders as they are (same file names, indexed separately). Intraday times are Warsaw time and are read as the UTC end of the bar. Hourly history starts 2024-08 and 5-minute 2026-07 (rolling windows: a newer download may no longer contain the oldest bars); intraday volume sums to only 65-90 % of the daily figure. `daily/macro` figures are dated by period, not release: read them with `ingestion.stooq.macro`, which adds a release lag. One exception to keeping them apart: a bad Hong Kong close (ours unchanged while Stooq moved more than 3 %, or a large one-day disagreement that reverses the next day) is replaced by Stooq's return when prices are read for validation; the database is not rewritten. First run (2026-12-14): 539 symbols compared, typical daily-return difference 0.0004 %, none above 2 % of days off; CN and HK names were not in the downloaded US/JP packages.

## Short interest (FINRA)

`short-sync` fetches FINRA's consolidated short interest (public API, no key, twice a month from late 2017) for the S&P 500 / Nasdaq-100 members and the US names you follow; `update` includes it. `short-test`, and `validate-all`, check two signals across stocks each publication: a rise in shares short and a rise in days-to-cover, both fixed in advance as bearish. A figure is used only from the 10th business day after its settlement date (FINRA publishes on the 7th or 8th); using the settlement date would be lookahead. Rows never enter the weights file (they are not per-stock).

## Company events

`events-sync [SYMBOL ...]` (also part of `update`) stores, for the core and followed US stocks, earnings announcements with estimate, actual, surprise and the next date (Yahoo, many years) and insider transactions (Nasdaq, about two years). Neither needs a key or contact address. `earnings-study` tests the earnings reaction and the drift after it (results in `HANDOFF.md`); insider transactions are collected, not yet tested.

## Qlib benchmark

`qlib-bench`: LightGBM on Alpha158 features plus 5-day reversal and 20-day momentum, test period 2024 on. It prints Qlib's daily rank IC next to ours (an independent check of the evaluator; they agreed to 4 decimals on the first run). A proposed factor that does not beat plain reversal adds nothing.

## Verified core (Lean 4)

`formal/` defines the gate (`passes`), the walk-forward window starts, the event day used by the event studies, the corroboration boost, score aggregation, BH adjustment and next-session placement, proves their properties (plus the decay formula over the reals), and compiles them into a small program. Proved about the gate: a lookahead or fewer than 5 folds never passes, and trying more hypotheses never turns a failure into a pass; about the windows: they fit the data, training precedes testing and test windows never overlap. CI builds it, refuses `sorry`, and requires the differential tests (`MARKET_OPS_REQUIRE_LEAN`). Not proved: the IC and t-statistic arithmetic itself, and that every caller uses these functions correctly. `tests/test_lean_model.py` feeds it and the Python the same random inputs; `tests/test_properties.py` checks the same statements on the Python with Hypothesis. Proofs are about the Lean model; the differential test is the link to the code. Build: install elan (`brew install elan-init`, or the `elan-init` entry of your Mac app catalog), then `cd formal && lake exe cache get && lake build` (`formal/.lake` should be a link to a folder outside iCloud; Mathlib is several GB).
