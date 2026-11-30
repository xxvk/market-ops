<!-- Sample output of `market-ops validate-all` run from a clean checkout: public example watchlist only (8 symbols), no private config, no Polymarket data in the database. Your own run writes private/reports/SUMMARY.md. -->

# market-ops validation summary

Run: 2026-11-30 19:33 · window 2018-01-01 .. 2026-12-01 · walk-forward 250 train / 60 test days

**22 hypotheses tested** (signal × ticker), BH-FDR alpha 0.05, min t 3.0. By chance alone about 1.1 would look significant at p < 0.05.

**Validated: 0. No signal passes out-of-sample IC, t and FDR. Every weight stays a placeholder.**

## Verdict by signal

| signal | tests | testable | IC > 0 | abs(t) >= 3 | verdict |
| --- | --- | --- | --- | --- | --- |
| fred_dgs10 | 2 | 2 | 2/2 | 0 | not validated (largest abs(t) 1.2 on MU, sign +) |
| fred_hy_oas | 2 | 2 | 0/2 | 0 | not validated (largest abs(t) 1.3 on MU, sign -) |
| gap | 8 | 8 | 3/8 | 0 | not validated (largest abs(t) 3.0 on 0700.HK, sign -) |
| vix | 2 | 2 | 0/2 | 0 | not validated (largest abs(t) 0.9 on NVDA, sign -) |
| vix_oc | 8 | 8 | 0/8 | 2 | not validated (largest abs(t) 4.0 on 0700.HK, sign -) |
| news tone (GDELT) | 0 | 0 | - | 0 | not run (rate-limited; use `validate-all --with-news` on your own network) |
| Polymarket | 0 | 0 | - | 0 | failed: LookupError: no markets for query 'recession' in the database; run `polymarket-sync` first |
| pre/post-market | 0 | 0 | - | 0 | no data yet: run `collect --all-watchlist --market US` every week or two (need ~310 days per symbol) |

## Strongest rows by abs(t) (positive and negative; signs are fixed in advance, negative is not flipped)

| signal | ticker | mkt | folds | oos IC | t | p | FDR q | validated |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| vix_oc | 0700.HK | HK | 31 | -0.086 | -4.01 | 0.0004 | 0.008 |  |
| vix_oc | 6857.T | JP | 31 | -0.097 | -3.59 | 0.0012 | 0.013 |  |
| gap | 0700.HK | HK | 32 | -0.056 | -2.97 | 0.0058 | 0.038 |  |
| vix_oc | 8035.T | JP | 31 | -0.079 | -2.90 | 0.0069 | 0.038 |  |
| gap | 0981.HK | HK | 32 | -0.053 | -2.67 | 0.0119 | 0.050 |  |
| vix_oc | 688981.SS | CN | 20 | -0.088 | -2.65 | 0.0158 | 0.050 |  |
| gap | 8035.T | JP | 32 | -0.048 | -2.59 | 0.0146 | 0.050 |  |
| vix_oc | 0981.HK | HK | 31 | -0.057 | -2.41 | 0.0225 | 0.057 |  |
| vix_oc | 603986.SS | CN | 30 | -0.066 | -2.40 | 0.0233 | 0.057 |  |
| gap | NVDA | US | 33 | 0.045 | 2.16 | 0.0381 | 0.084 |  |
| gap | MU | US | 33 | 0.031 | 1.53 | 0.1370 | 0.274 |  |
| gap | 6857.T | JP | 32 | -0.033 | -1.32 | 0.1979 | 0.332 |  |
| fred_hy_oas | MU | US | 8 | -0.036 | -1.31 | 0.2323 | 0.332 |  |
| vix_oc | NVDA | US | 33 | -0.032 | -1.30 | 0.2014 | 0.332 |  |
| fred_dgs10 | MU | US | 32 | 0.030 | 1.21 | 0.2365 | 0.332 |  |

## Mean OOS IC by signal and market

| signal / market | n | mean IC | se | IC > 0 |
| --- | --- | --- | --- | --- |
| fred_dgs10 / US | 2 | 0.025 | 0.004 | 100% |
| fred_hy_oas / US | 2 | -0.020 | 0.016 | 0% |
| gap / CN | 2 | -0.012 | 0.012 | 50% |
| gap / HK | 2 | -0.055 | 0.001 | 0% |
| gap / JP | 2 | -0.041 | 0.007 | 0% |
| gap / US | 2 | 0.038 | 0.007 | 100% |
| vix / US | 2 | -0.019 | 0.001 | 0% |
| vix_oc / CN | 2 | -0.077 | 0.011 | 0% |
| vix_oc / HK | 2 | -0.072 | 0.014 | 0% |
| vix_oc / JP | 2 | -0.088 | 0.009 | 0% |
| vix_oc / US | 2 | -0.028 | 0.004 | 0% |

## Mean OOS IC by signal and domain (domain tags from the watchlist; indicative only)

| signal / domain | n | mean IC | se | IC > 0 |
| --- | --- | --- | --- | --- |
| fred_dgs10 / ai_compute | 1 | 0.021 | - | 100% |
| fred_dgs10 / memory_storage | 1 | 0.030 | - | 100% |
| fred_hy_oas / ai_compute | 1 | -0.004 | - | 0% |
| fred_hy_oas / memory_storage | 1 | -0.036 | - | 0% |
| gap / ai_compute | 3 | -0.011 | 0.029 | 33% |
| gap / ai_internet | 1 | -0.056 | - | 0% |
| gap / memory_storage | 2 | 0.016 | 0.015 | 100% |
| gap / semi_equipment | 2 | -0.041 | 0.007 | 0% |
| vix / ai_compute | 1 | -0.020 | - | 0% |
| vix / memory_storage | 1 | -0.018 | - | 0% |
| vix_oc / ai_compute | 3 | -0.059 | 0.016 | 0% |
| vix_oc / ai_internet | 1 | -0.086 | - | 0% |
| vix_oc / memory_storage | 2 | -0.045 | 0.021 | 0% |
| vix_oc / semi_equipment | 2 | -0.088 | 0.009 | 0% |

Domain and market are confounded (e.g. semi_equipment is mostly Japanese names), so a domain gap here is not yet evidence that a source weighs differently by domain; compare within one market once there is more data.

Not counted as hypotheses: 6 non-US `vix` rows (target includes the overnight gap; see `vix_oc`).

## Not covered in this run

- GDELT news tone: not run (rate-limited; use `validate-all --with-news` on your own network)
- FRED macro: run
- EDGAR: no saved report; set MARKET_OPS_SEC_UA and run `edgar` to refresh
- Pre/post-market signal: no data yet: run `collect --all-watchlist --market US` every week or two (need ~310 days per symbol)
- Recency half-life and corroboration boost are untested placeholders (need minute-level news).
- ticker_sensitivity by domain needs domain-tagged news; not estimable from prices alone.
