# Data: what we hold, what it means, where it misleads

For people and agents using the data. This file holds only what stays true between downloads. **For row counts and date
ranges run `python -m cli.main data-status`.** `docs/SOURCES.md` is a different thing: the catalog of sources we may add.

## Rules that apply to every source

- **`known_at` is when we could have acted**, not when something happened or was published. Test only with what was known.
- Documents of kind `late` (first seen long after publication) stay out of confirmatory tests. Kind `research` is never read by validation or weights.
- Watchlist, holdings and account lists live in `private/` (not in git). Holdings never enter an external request, validation or weighting.
- Files under `private/data/` sync through iCloud: never open a database from two machines at once; evicted files may need downloading.
- "Use" below: **validation** = may feed a pre-registered test; **check only** = never written into validation tables; **research only** = reading aid.

## Where things are

- `private/data/market-ops.db`: everything collected for the watchlist (schema: `storage/schema.sql`). Use `storage.SqliteStore`.
- `private/data/universe.db`: daily prices for the S&P 500 and Nasdaq-100 research universe (members: `universe.json`, today's members, so history has **survivorship bias**).
- `private/data/stooq/`: archives downloaded by hand.
- `data/cache/`: request caches; safe to delete, not the record.

## Prices

### Daily bars, yfinance (`bars_daily`; read with `validation.db_data.db_loader`)
- Unofficial, free, may be throttled. `adj=1` is split and dividend adjusted, `adj=0` split only. Adjusted history is as of the fetch.
- Known after that exchange's close. A covered window is not fetched again, so run `update` for new bars.
- **Some Hong Kong closes are wrong.** `db_loader` repairs two patterns from Stooq at read time (`ingestion/stooq_patch.py`). Raw `store.daily()` and `research-export` are **not** repaired. Other markets are not repaired.
- Use: validation.

### Intraday bars, yfinance (`bars_intraday`, 1-minute; `ingestion/intraday.py`)
- `ts` is UTC. Includes pre/post-market, where volume is reported as 0.
- Yahoo keeps about 30 days: anything not collected in time is gone for good.
- Use: validation.

### Stooq archives (`ingestion/stooq.py`: `index(interval=...)`, `lookup`, `read`, `macro`)
- Updated only when the user downloads again (the site has a bot check; do not automate around it).
- Folders `daily/`, `hourly/`, `5 min/` share file names: always pass `interval`.
- Names: `aapl.us`, `7203.jp`, `0700.hk` (zero-padded). `lookup` maps our US, `.T` and `.HK` symbols; London (`.uk`) files have no mapping yet. No China A-shares.
- London: mostly shares and funds, only a small part tracks commodities. Spot metals are not there (use `xauusd`, `xagusd` under `daily/world`). Files carry no name or currency (pence, pounds and dollars are mixed), many funds are thinly traded, and `lse stocks intl` is mostly stale.
- Intraday: read as UTC **bar end**. Intraday volume sums to well under the daily figure, so do not use it as total volume. Recent history only, apparently a rolling window: keep old downloads.
- Adjustment differs from yfinance for some names: compare returns, not levels. Stooq also lacks the odd session, and its last bar may be taken before the close.
- **Macro (`daily/macro`)** is dated by the period described, not by release, and only the latest revision is kept. Use `stooq.macro`, which adds a deliberately late `available` date (75 days); it is a guess, not a release calendar.
- Use: check only (plus the HK repair above). Intraday and macro feed nothing yet.

## Events and positioning

### Earnings (`earnings`; `events-sync`)
- yfinance. `at` is the announcement instant (UTC); `eps_actual` is empty until reported; future dates are estimates that can move.
- `eps_estimate` is recorded after the fact and may not be the consensus at the time.
- Only names that were synced; the universe needs its own sync. Use: validation.

### Insider trades (`insider_trades`; `events-sync`)
- Nasdaq public endpoint, US only, about two years. Treat as public **two business days after** `date`. Use: validation, short history.

### Short interest (`short_interest`; `short-sync`)
- FINRA, US, twice a month. `settlement` is not publication: known from the **10th business day** after it (`ingestion/finra.py`). Use: validation.

### Exchange filings (`documents`, `filing:*`; `filings-sync`)
- cninfo (CN), HKEXnews (HK): undocumented web endpoints that can break. EDINET (JP): needs the user's key.
- `known_at` is the exchange's timestamp; date-only CN items count from 23:59 Beijing.
- Titles and types, not full text. Use: validation, magnitude only (no direction).
- The `filings` table is for SEC 8-K (`edgar`), which needs `MARKET_OPS_SEC_UA` from the user; empty until then.

## Text and attention

### Feeds and Federal Register (`documents`, `feed:*` and `archive:*`)
- RSS keeps only recent items, so history accumulates from the day we started; a first sync is almost all `late`.
- Federal Register has full history, `known_at` = publication morning. Use: validation (not `late` rows).

### X posts (`documents`, `x:*`; `x-sync`, `x-backfill`, `x-score`)
- Through the local `x` CLI. Backfilled posts are all `late`: exploratory only. The timeline reaches back about 800 posts; history is incomplete, and deleted posts are never seen (selection bias).
- Direction comes from a word list, not from understanding the post. Use: forward `tweet` rows only for confirmation.

### Perplexity (`documents`, `pplx:*`, kind `research`; `private/data/pplx/`)
- Model answers: can be wrong or unsourced, and cannot be reproduced for a past date. Costs the user's weekly quota.
- Use: research only. Never a signal unless a hypothesis is registered first.

### GDELT news tone (`news_daily`)
- Has not returned usable results here (rate limits). Treat as absent unless `data-status` shows rows.

### Attention and macro (`macro_series`)
- `wiki:*`: English Wikipedia daily pageviews, lags about a day, weak proxy for non-US names.
- FRED ids (for example `DGS10`): dated by observation, not release, latest revision only. Add a lag before testing.

### Polymarket (`pm_markets`, `pm_prices`; `polymarket-sync`)
- Daily price at 00:00 UTC of its date. Thin markets give noisy probabilities; price-threshold markets are excluded as circular.

## Results so far

`reports` holds past runs. Read `HANDOFF.md` section 3 before claiming a signal works: nothing is validated into weights.

## Keeping this file right

Add or change a source here in the same change that adds or changes its code. No counts, no watchlist names.
