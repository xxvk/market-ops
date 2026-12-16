# HANDOFF: picking this project up on another machine

Written at 0.1.0rc1, last updated 2026-12-16. Read this first (agents: `AGENTS.md` and `docs/DATA.md` describe the data), then [TODO/TODO-0.1.md](TODO/TODO-0.1.md) for open work, [docs/SOURCES.md](docs/SOURCES.md) for the information-source catalog (what each source is for, how it is judged, what is done and what is waiting) and [CHANGELOG.md](CHANGELOG.md) for what the RC covers. Real names, account ids and notes that must not be public are in `private/HANDOFF-PRIVATE.md` (gitignored, synced by iCloud only).

## 1. Two ways to continue

| | A. Same iCloud folder (the vault) | B. Fresh `git clone` |
|---|---|---|
| You get | everything, including `private/` (real watchlist, configs, database, reports) and `data/cache/` | only the public code and example configs |
| Missing | nothing (but see the venv and iCloud caveats below) | your real watchlist and tuned configs, the database (prices, Polymarket, minute bars), reports |
| Use when | you are on your own Mac with iCloud Drive | you want a clean checkout, or a machine without your iCloud |

With B you can run everything on the public examples (`docs/SAMPLE-SUMMARY.md` shows what you get), but the minute bars you collected are **not recoverable** from git: copy `private/data/market-ops.db` over yourself or keep working in A.

## 2. Setup checklist (either way)

1. **Get the code**: iCloud has synced the folder, or `git clone https://github.com/xxvk/market-ops.git`.
2. **Recreate the virtualenv. Do not reuse a synced `.venv`**: it holds absolute paths and machine-specific binaries.
   ```bash
   rm -rf .venv && python3 -m venv .venv && .venv/bin/pip install -e ".[dev,vec]"
   ```
   Python 3.10+ (developed on 3.14, CI on 3.12). If `sqlite-vec` cannot load on your Python the code falls back to no vectors; nothing else needs it.
3. **Run the tests**: `.venv/bin/python -m pytest -q` (offline; expect all green. Some tests skip: the Lean ones until `cd formal && lake build`, the RD-Agent ones without macOS and the `rdagent4qlib` conda env, and private-config cases without `private/`. On 2026-12-16: 188 passed, 9 skipped).
4. **Check the private folder** (mode A): `ls private/config private/data` should show `watchlist.yaml`, `weights.generated.yaml`, `market-ops.db`. If files show as iCloud placeholders (a cloud icon, `.icloud`), right-click the folder in Finder and choose *Download Now*; "Optimize Mac Storage" can evict them.
5. **Environment**: `export MARKET_OPS_SEC_UA="Your Name you@example.com"` (SEC requires a contact; only `edgar` needs it). Secrets, if any, go in `private/.env` (template: `private/.env.example`).
6. **Smoke test**:
   ```bash
   .venv/bin/python -m cli.main db            # row counts; polymarket and daily bars should be non-zero in mode A
   .venv/bin/python -m cli.main watchlist     # your real list in A, the 8-symbol example in B
   .venv/bin/python -m cli.main validate-all  # minutes on the first run (downloads), seconds after (served from the db)
   ```
7. **Cloudflare** (only for 0.5 work): `npx wrangler login` is per machine and per user; nothing in this repo depends on it yet.

## 3. State of the project

- **Version 0.1.0rc1.** The weight model, walk-forward validation with FDR control, watchlist, SQLite store, `validate-all`, IPO study and minute collector exist and are tested (188 passed and 9 skipped on 2026-12-16, offline).
- **Result so far: nothing is validated.** The `validate-all` of 2026-12-02 ran 424 hypotheses and 0 pass (about 21 false positives are expected by chance at p<.05); every weight is a placeholder. That is a legitimate outcome of a strict test, not a bug. Do not "fix" it by loosening thresholds.
- **Open in 0.1**: GDELT news tone never returned a real result (rate limit); per-domain ticker sensitivity needs domain-tagged news; pre/post-market data is still accumulating. Details in `TODO/TODO-0.1.md`.
- **Next stages**: see [ROADMAP.md](ROADMAP.md) (0.2 local pipeline, 0.3 UI, 0.4 refinement, 0.5 Cloudflare API, 0.6 AI-native UI).

### Added since the first handoff (2026-12-01/02)

- **Exchange announcements** (`ingestion/asia_filings.py`, `ingestion/edinet.py`, `cli/filings_cmds.py`): cninfo (China), HKEXnews (Hong Kong), EDINET API v2 (Japan). Free, history back to 2018, about 13k documents stored (`kind="archive"`, `source="filing:*"`). `known_at` is the exchange's own timestamp; cninfo items that only carry a date are stamped 23:59 Beijing so they are not used before the next session (no lookahead). The cninfo and HKEX endpoints are undocumented web endpoints: re-check them if they break.
- **Announcement event study** (`validation/filing_events.py`, wired into `validate-all` and `SUMMARY.md`): per (source, type), does the 2-day market-adjusted move exceed a normal day? Magnitude only, BH-FDR across all rows, plus a trailing-volatility control. Findings so far: quarterly/interim/final results (HK), quarterly reports (JP) and some CN types move prices more than a normal day under both tests; buybacks and several misc types lose significance once volatility is controlled. This does **not** feed any weight (no direction, correlated same-day events make the t optimistic).
- **Perplexity helper** (`ingestion/pplx*.py`, `cli/pplx_cmds.py`, `config/pplx.yaml`): optional, needs the local `pwm` CLI and a Perplexity Pro login. Guarded by a fail-closed quota budget (per-run, per-day, per-week caps and a reserve floor, ledger in `private/data/pplx_ledger.jsonl`). Its answers are stored as `kind="research"` and are **never** read by validation or weights until a hypothesis is registered. Skip it if you do not use Perplexity.
- **EDINET key**: required for Japan only. Lookup order is env `MARKET_OPS_EDINET_KEY`, then macOS Keychain item `market-ops-edinet-key`, then `private/.env`. Get your own key from the EDINET API site; never commit it.

### Earnings surprise: reaction yes, drift no (2026-12)

`earnings-study` (`validation/earnings_study.py`, `validation/earnings_drift.py`) runs on the research universe, with the sign fixed in advance (a beat goes up, a miss goes down).

- **Reaction:** surprise and the 2-day market-adjusted return move together (rank IC about +0.22, more than 17,000 events, holds in both halves of the period).
- **Drift: not found.** 17,810 reports, 525 symbols, horizons of 5 and 20 trading days from close(d+1), weekly cross-sectional rank IC with a Newey-West t, BH-FDR: nothing is significant (smallest q 0.49). A pooled t would have shown 2.46 at 20 days; clustering by week gives 1.55.
- **So** in this universe the surprise is priced on the day; it is not something to trade afterwards.
- **Limits:** large caps only (S&P 500 and Nasdaq-100 since 2018); the user's own names have too few reports per week to be tested this way; yfinance estimates are recorded after the fact; nothing is written to the weights file.

### Adding information sources

The catalog in [docs/SOURCES.md](docs/SOURCES.md) (sections A-G, with statuses) is the reference: pick from it, build, then update the status there. Section 4 of that file says where each kind of source goes in the code and which tests every new signal needs. Waiting on you: the X account list and a go-ahead to test `x timeline --guest`; your SEC contact string to run the SEC-based sources (A2, B1, B7).

## 4. Chores only a human does

| Chore | Why | Cadence |
|---|---|---|
| `.venv/bin/python -m cli.main collect --all-watchlist --market US` | Yahoo keeps only ~30 days of 1m bars; whatever is not copied into the db is lost, and the pre/post-market signal needs ~310 days | every 1-2 weeks (last run 2026-11-30, so by 2026-12-14) |
| `collect` right after a notable IPO | listing-day price discovery is gone after about a month | when it happens |
| `validate-all --with-news` on your own network | GDELT rate-limits shared/datacentre IPs | once, then refresh when wanted |
| `polymarket-sync` | refreshes open prediction markets | before a validation run |
| `.venv/bin/python -m cli.main feeds-sync` | RSS keeps only the latest items; items first seen late are `late` and unusable; Wikipedia and Federal Register are incremental | at least daily |
| `.venv/bin/python -m cli.main filings-sync --days 3` | exchange announcements: add new ones daily (use `--since YYYY-MM-DD` to backfill; JP needs the EDINET key) | daily |
| `.venv/bin/python -m cli.main update` | refreshes every market-data source (replaces running the syncs one by one) | daily or before a validation run |
| commit, push, tag | the project rules forbid agents from doing it | when you decide |

## 5. Things that already bit us

- **A few source files silently reverted to older versions** during development (cause not confirmed; iCloud sync is the suspect). After a sync, run `git status` and the tests before trusting the tree; commit often.
- **SQLite on iCloud**: WAL mode creates side files. Never use the same `market-ops.db` from two machines at the same time; quit the other one first.
- **FRED** stalls requests whose User-Agent is only a tool name; the code sends a browser-style string.
- **GDELT** blocked the development machine's IP after a burst of probes; keep requests at one per 5 s and run it from your own network.
- **Yahoo reports 0 volume on pre/post-market bars**, so those features use price only; regular-session bars need volume > 0 (an IPO's zero-volume quotes before the first trade are not an opening price).
- **Non-US VIX signal**: US news arrives after Asian markets close, so close-to-close `vix` contains the overnight gap and never gets a prior; use `vix_oc`.
- **STAR market**: no price limit for the first 5 trading days after an IPO; `yfinance` prices are split-adjusted (see `split_factor` in `config/ipos.yaml`).
- **RSS items you see late are worthless for testing** (the market already reacted), so a feed's first sync is almost all `late` and data only accumulates from later syncs.
- **ElementTree pitfall**: a childless XML element is falsy, so `a or b` silently skips it; the parser uses explicit `is not None` checks (a test caught this).
- **cninfo timestamps are mixed**: most are date-only (00:00 Beijing), a few carry a real time. Treating 00:00 as the publication moment would be lookahead; see `cn_known_at`. Date-only stamps still blur CN effects.
- **HKEXnews** needs `lang=EN` (not `E`), and a busy window returns `hasNextRow`: the code splits the window and retries.
- **Event-study baseline**: comparing against all sessions made strong events inflate the baseline; the baseline is announcement-free sessions, and tickers with too little baseline (new listings, or a type announced on >40% of sessions) are set aside as "dense".
- **Perplexity quota is a weekly rolling quota** (not monthly, not daily); the counter has been seen recovering sooner than 7 days, so the real window is unverified. `pwm usage` has no JSON output, so the table is regex-parsed.
- **Bad Hong Kong closes from Yahoo** are patched from the hand-downloaded Stooq archive when validation reads prices (`ingestion/stooq_patch.py`; rules in `docs/GUIDE.md`). The database keeps the Yahoo values, `research-export` reads them unpatched, and the archive only updates when you download it again. Replaying an older run can differ slightly on the patched names.
- **Reports name the real watchlist**, so they default to `private/reports/`. Publish a sample with `validate-all --report-dir <dir>` from a clean private dir.

## 6. Decisions and why (so nobody re-litigates them)

- **Free sources only**; paid APIs only if free data is shown to be the bottleneck.
- **Validate before weighting**; **signs fixed before the test**; a significant result in the unexpected direction is a new hypothesis for new data.
- **Public code, private values**: `config/` are examples, `private/config/` overrides them.
- **SQLite + optional sqlite-vec** as the local store (D1 is SQLite, so one schema serves both); the project must run without any cloud account. Vectorize is not created: no corpus yet.
- **Own rank-IC instead of Qlib** (see README); Qlib/FinRL are 0.4 candidates only if they beat the plain approach on held-out data.
- **IPO study is descriptive** (17 IPOs split over four markets cannot support significance).
- **Announcement study is magnitude-only and descriptive for now**: it answers "does this type of announcement move the stock", not "which way". Direction needs a text scorer and a pre-registered hypothesis first.
- **Perplexity output is a research aid, not a signal source**, until forward-tested under the usual protocol.
- **Polymarket**: price-threshold and short-horizon up/down markets are excluded (circular with the price); the nvidia and bitcoin sets are disabled with reasons in the config.

## 7. Rules for agents working here

- Never run `git add`, `commit`, `push` or `tag`; leave changes in the working tree (see `AGENTS.md` at the vault root).
- Keep hand-written files under 300 lines (`python scripts/check_lines.py`; new CLI arguments go in `cli/parser.py`, dispatch in `cli/main.py`); run `pytest` before reporting done.
- Never put secrets, real watchlist names, account ids or the user's email in tracked files. Private material goes under `private/`.
- Do not flip a negative IC into a signal, do not retune thresholds to get a pass, and report "not enough evidence" as such.
- Treat TODO items marked 🧑 as the user's to do.

### A prompt that resumes the work in Claude Code

> Read `HANDOFF.md`, `TODO/TODO-0.1.md`, `ROADMAP.md` and `CHANGELOG.md` in `market-ops`. Run the tests, then tell me the state in five lines and propose the next step. Follow the rules in section 7.

## 8. Command cheat sheet

```bash
.venv/bin/python -m cli.main validate-all [--with-news] [--report-dir DIR]
.venv/bin/python -m cli.main validate --watchlist --market JP
.venv/bin/python -m cli.main watchlist [--market US] [--domain space]
.venv/bin/python -m cli.main polymarket [--also-window 120/30]   # offline, from the db
.venv/bin/python -m cli.main polymarket-sync [--refresh]
.venv/bin/python -m cli.main edgar NVDA AAPL                      # needs MARKET_OPS_SEC_UA
.venv/bin/python -m cli.main ipo                                  # IPO event study
.venv/bin/python -m cli.main earnings-study                       # earnings reaction and drift (run events-sync first)
.venv/bin/python -m cli.main filings-sync [--market CN|HK|JP] [--only SYMBOL] [--days N | --since DATE]
.venv/bin/python -m cli.main pplx-usage                           # Perplexity quota (needs pwm)
.venv/bin/python -m cli.main pplx-brief --market US --dry-run     # batched daily brief; drop --dry-run to spend quota
.venv/bin/python -m cli.main collect [SYMBOL ...] [--all-watchlist --market US]
.venv/bin/python -m cli.main db                                   # row counts
.venv/bin/python scripts/check_lines.py && .venv/bin/python -m pytest -q
```

## Auto research and the formal core (2026-12-14)

See `docs/GUIDE.md` ("Auto research", "Verified core"). State: **our own `autoresearch` loop is the main proposer; first RD-Agent loop done** (15 factor scripts, 1 candidate that is not validated); the backtest step was fixed afterwards and has not been rerun inside a full loop. Ollama runs as a background service (`brew services`), stop it with `brew services stop ollama` if unwanted. Heavy files live outside iCloud in `~/.cache/market-ops` and in conda/elan folders, so a new Mac has to set them up again; nothing of the research state other than `private/research/` travels with the repo. The 32 GB Mac mini is a candidate for the long runs once the first run works here.

## Toolchain and research data on a new Mac

Lean comes from `elan` (Homebrew `elan-init`, or the Mac app catalog); the project pins its version in `formal/lean-toolchain`. The research universe database (`private/data/universe.db`) travels with iCloud; only the working export outside iCloud has to be rebuilt with `research-export`. As with the main database, never open it from two machines at once.

## 9. Not verified

This file was written on one machine. The steps in sections 1 and 2 have not been tried on a second computer: the iCloud placeholder behaviour, `sqlite-vec` loading on a different Python, and the GitHub Actions run are the likeliest places for surprises. Update this file with what you find.
