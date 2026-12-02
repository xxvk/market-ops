<!-- Sample output of `market-ops validate-all` from a clean checkout: public example watchlist only (8 symbols), no private config, empty database (no Polymarket data, no feeds, no Wikipedia pageviews). Your own run writes private/reports/SUMMARY.md. -->

# market-ops validation summary

Run: 2026-11-30 20:34 · window 2018-01-01 .. 2026-12-01 · walk-forward 250 train / 60 test days

**54 hypotheses tested** (signal × ticker), BH-FDR alpha 0.05, min t 3.0. By chance alone about 2.7 would look significant at p < 0.05.

**Validated: 0. No signal passes out-of-sample IC, t and FDR. Every weight stays a placeholder.**

## Verdict by signal

| signal | tests | testable | IC > 0 | abs(t) >= 3 | verdict |
| --- | --- | --- | --- | --- | --- |
| fred_dgs10 | 2 | 2 | 2/2 | 0 | not validated (largest abs(t) 1.2 on MU, sign +) |
| fred_hy_oas | 2 | 2 | 0/2 | 0 | not validated (largest abs(t) 1.3 on MU, sign -) |
| gap | 8 | 8 | 3/8 | 0 | not validated (largest abs(t) 3.0 on 0700.HK, sign -) |
| skew | 2 | 2 | 0/2 | 0 | not validated (largest abs(t) 1.6 on NVDA, sign -) |
| skew_oc | 6 | 6 | 2/6 | 0 | not validated (largest abs(t) 0.8 on 6857.T, sign -) |
| vix | 2 | 2 | 0/2 | 0 | not validated (largest abs(t) 0.9 on NVDA, sign -) |
| vix9d_vix | 2 | 2 | 2/2 | 0 | not validated (largest abs(t) 1.2 on NVDA, sign +) |
| vix9d_vix_oc | 6 | 6 | 0/6 | 0 | not validated (largest abs(t) 2.1 on 0981.HK, sign -) |
| vix_oc | 8 | 8 | 0/8 | 2 | not validated (largest abs(t) 4.0 on 0700.HK, sign -) |
| vix_term | 2 | 2 | 0/2 | 0 | not validated (largest abs(t) 0.6 on MU, sign -) |
| vix_term_oc | 6 | 6 | 0/6 | 3 | not validated (largest abs(t) 3.4 on 6857.T, sign -) |
| vvix | 2 | 2 | 0/2 | 0 | not validated (largest abs(t) 2.4 on NVDA, sign -) |
| vvix_oc | 6 | 6 | 0/6 | 3 | not validated (largest abs(t) 3.3 on 6857.T, sign -) |
| news tone (GDELT) | 0 | 0 | - | 0 | not run (rate-limited; use `validate-all --with-news` on your own network) |
| Polymarket | 0 | 0 | - | 0 | failed: LookupError: no markets for query 'recession' in the database; run `polymarket-sync` first |
| Wikipedia attention | 0 | 0 | - | 0 | no pageviews stored yet: run `feeds-sync` |
| pre/post-market | 0 | 0 | - | 0 | no data yet: run `collect --all-watchlist --market US` every week or two (need ~310 days per symbol) |

## Strongest rows by abs(t) (positive and negative; signs are fixed in advance, negative is not flipped)

| signal | ticker | mkt | folds | oos IC | t | p | FDR q | validated |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| vix_oc | 0700.HK | HK | 31 | -0.086 | -4.01 | 0.0004 | 0.020 |  |
| vix_oc | 6857.T | JP | 31 | -0.097 | -3.59 | 0.0012 | 0.026 |  |
| vix_term_oc | 6857.T | JP | 30 | -0.101 | -3.41 | 0.0019 | 0.026 |  |
| vix_term_oc | 0700.HK | HK | 31 | -0.074 | -3.38 | 0.0020 | 0.026 |  |
| vvix_oc | 6857.T | JP | 30 | -0.091 | -3.28 | 0.0027 | 0.026 |  |
| vix_term_oc | 8035.T | JP | 30 | -0.092 | -3.25 | 0.0029 | 0.026 |  |
| vvix_oc | 8035.T | JP | 30 | -0.085 | -3.19 | 0.0034 | 0.026 |  |
| vvix_oc | 0700.HK | HK | 31 | -0.070 | -3.07 | 0.0046 | 0.031 |  |
| gap | 0700.HK | HK | 32 | -0.056 | -2.97 | 0.0058 | 0.035 |  |
| vix_oc | 8035.T | JP | 31 | -0.079 | -2.90 | 0.0069 | 0.037 |  |
| vvix_oc | 0981.HK | HK | 31 | -0.066 | -2.82 | 0.0085 | 0.042 |  |
| gap | 0981.HK | HK | 32 | -0.053 | -2.67 | 0.0119 | 0.054 |  |
| vix_oc | 688981.SS | CN | 20 | -0.088 | -2.65 | 0.0158 | 0.061 |  |
| gap | 8035.T | JP | 32 | -0.048 | -2.59 | 0.0146 | 0.061 |  |
| vvix_oc | 688981.SS | CN | 20 | -0.095 | -2.57 | 0.0189 | 0.066 |  |

## Mean OOS IC by signal and market

| signal / market | n | mean IC | se | IC > 0 |
| --- | --- | --- | --- | --- |
| fred_dgs10 / US | 2 | 0.025 | 0.004 | 100% |
| fred_hy_oas / US | 2 | -0.020 | 0.016 | 0% |
| gap / CN | 2 | -0.012 | 0.012 | 50% |
| gap / HK | 2 | -0.055 | 0.001 | 0% |
| gap / JP | 2 | -0.041 | 0.007 | 0% |
| gap / US | 2 | 0.038 | 0.007 | 100% |
| skew / US | 2 | -0.034 | 0.006 | 0% |
| skew_oc / CN | 2 | 0.006 | 0.011 | 50% |
| skew_oc / HK | 2 | -0.000 | 0.010 | 50% |
| skew_oc / JP | 2 | -0.023 | 0.000 | 0% |
| vix / US | 2 | -0.019 | 0.001 | 0% |
| vix9d_vix / US | 2 | 0.018 | 0.006 | 100% |
| vix9d_vix_oc / CN | 2 | -0.032 | 0.003 | 0% |
| vix9d_vix_oc / HK | 2 | -0.044 | 0.002 | 0% |
| vix9d_vix_oc / JP | 2 | -0.034 | 0.007 | 0% |
| vix_oc / CN | 2 | -0.077 | 0.011 | 0% |
| vix_oc / HK | 2 | -0.072 | 0.014 | 0% |
| vix_oc / JP | 2 | -0.088 | 0.009 | 0% |
| vix_oc / US | 2 | -0.028 | 0.004 | 0% |
| vix_term / US | 2 | -0.006 | 0.005 | 0% |
| vix_term_oc / CN | 2 | -0.061 | 0.004 | 0% |
| vix_term_oc / HK | 2 | -0.068 | 0.006 | 0% |
| vix_term_oc / JP | 2 | -0.097 | 0.004 | 0% |
| vvix / US | 2 | -0.031 | 0.011 | 0% |
| vvix_oc / CN | 2 | -0.074 | 0.021 | 0% |
| vvix_oc / HK | 2 | -0.068 | 0.002 | 0% |
| vvix_oc / JP | 2 | -0.088 | 0.003 | 0% |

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
| skew / ai_compute | 1 | -0.040 | - | 0% |
| skew / memory_storage | 1 | -0.028 | - | 0% |
| skew_oc / ai_compute | 2 | -0.008 | 0.003 | 0% |
| skew_oc / ai_internet | 1 | 0.010 | - | 100% |
| skew_oc / memory_storage | 1 | 0.017 | - | 100% |
| skew_oc / semi_equipment | 2 | -0.023 | 0.000 | 0% |
| vix / ai_compute | 1 | -0.020 | - | 0% |
| vix / memory_storage | 1 | -0.018 | - | 0% |
| vix9d_vix / ai_compute | 1 | 0.024 | - | 100% |
| vix9d_vix / memory_storage | 1 | 0.012 | - | 100% |
| vix9d_vix_oc / ai_compute | 2 | -0.037 | 0.009 | 0% |
| vix9d_vix_oc / ai_internet | 1 | -0.042 | - | 0% |
| vix9d_vix_oc / memory_storage | 1 | -0.035 | - | 0% |
| vix9d_vix_oc / semi_equipment | 2 | -0.034 | 0.007 | 0% |
| vix_oc / ai_compute | 3 | -0.059 | 0.016 | 0% |
| vix_oc / ai_internet | 1 | -0.086 | - | 0% |
| vix_oc / memory_storage | 2 | -0.045 | 0.021 | 0% |
| vix_oc / semi_equipment | 2 | -0.088 | 0.009 | 0% |
| vix_term / ai_compute | 1 | -0.002 | - | 0% |
| vix_term / memory_storage | 1 | -0.011 | - | 0% |
| vix_term_oc / ai_compute | 2 | -0.063 | 0.001 | 0% |
| vix_term_oc / ai_internet | 1 | -0.074 | - | 0% |
| vix_term_oc / memory_storage | 1 | -0.057 | - | 0% |
| vix_term_oc / semi_equipment | 2 | -0.097 | 0.004 | 0% |
| vvix / ai_compute | 1 | -0.043 | - | 0% |
| vvix / memory_storage | 1 | -0.020 | - | 0% |
| vvix_oc / ai_compute | 2 | -0.081 | 0.015 | 0% |
| vvix_oc / ai_internet | 1 | -0.070 | - | 0% |
| vvix_oc / memory_storage | 1 | -0.053 | - | 0% |
| vvix_oc / semi_equipment | 2 | -0.088 | 0.003 | 0% |

Domain and market are confounded (e.g. semi_equipment is mostly Japanese names), so a domain gap here is not yet evidence that a source weighs differently by domain; compare within one market once there is more data.

Not counted as hypotheses: 6 non-US `vix` rows (target includes the overnight gap; see `vix_oc`).

## Not covered in this run

- GDELT news tone: not run (rate-limited; use `validate-all --with-news` on your own network)
- FRED macro: run
- EDGAR: no saved report; set MARKET_OPS_SEC_UA and run `edgar` to refresh
- Pre/post-market signal: no data yet: run `collect --all-watchlist --market US` every week or two (need ~310 days per symbol)
- Recency half-life and corroboration boost are untested placeholders (need minute-level news).
- ticker_sensitivity by domain needs domain-tagged news; not estimable from prices alone.
