# Changelog

## 0.1.0rc1

Goal of 0.1: define the three-dimensional weight (source x domain x ticker) and validate every weight out of sample. No trading logic.

**What is in**
- Weight model with recency decay and corroboration boost, and the aggregation to a [-1, 1] score.
- Walk-forward rank-IC validation (250 train / 60 test days), Student-t p-values and Benjamini-Hochberg FDR across every hypothesis; priors only for rows with positive OOS IC, t >= 3 and FDR q < 0.05.
- Signals: overnight gap, VIX change (close-to-close and next-day open-to-close), GDELT news tone, Polymarket probability changes (with market filters and per-market direction rules), FRED yield and credit-spread changes, EDGAR 8-K reaction size (event study), IPO event study.
- Watchlist of 45 instruments across US / JP / CN / HK, per-market benchmarks, descriptive profiles for young listings.
- SQLite store (D1-compatible schema) with daily prices, intraday bars, Polymarket, filings, news, macro series and reports; optional sqlite-vec.
- `validate-all` -> SUMMARY.md with a verdict per signal, generated weights file kept apart from hand-written priors.
- Lookahead audit tests for every predictive signal; offline end-to-end test with a planted effect.
- Line-count gate and CI.

**Results of the first full run (private watchlist, 139 hypotheses):** nothing validated. Expect about 7 false positives at p < 0.05 by chance alone. Asian overnight gaps tend to revert intraday (significantly negative IC after FDR); signs are fixed in advance, so this is a hypothesis for later, not a signal.

**Known limits of this RC**
- GDELT news tone has never produced a real result (the free API rate-limited the development machine). Run `validate-all --with-news` on your own network.
- `ticker_sensitivity` by domain is still hand-written placeholder; estimating it needs domain-tagged news.
- Pre/post-market signal cannot be tested yet: Yahoo keeps no history, the collector must run for roughly a year (`collect --all-watchlist --market US`).
- Only US stocks have a filings source (EDGAR). JP/CN/HK filings (EDINET, cninfo, HKEXnews) are not wired.
- Recency half-life and corroboration boost are untested placeholders (need minute-level news).
- IPO offer prices and greenshoe facts come from news reports, not prospectuses.
- Data comes from yfinance (unofficial, no SLA).
