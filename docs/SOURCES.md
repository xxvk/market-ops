# Information source catalog / 信息源清单

The reference list of candidate sources for market-ops, the criteria used to judge them, and the status of each. Use it to decide what to add next and to avoid re-researching what is already known. Drafted 2026-11-30; **re-verify any ✔ fact before depending on it** (APIs and prices change).

Status legend: **done** = collected or tested in the repo · **code-pending** = adapter can be written and tested offline, but a real run needs something from the user (e.g. a SEC contact string) · **pending** = approved idea, not built · **parked** = wait for a condition · **rejected** = not recommended, reason given.

## 1. How a source is judged

1. **Backtestable?** A free, timestamped archive exists, or the source can only be collected forward from today (then it accumulates like the minute bars).
2. **Clean timestamp?** Scheduled releases beat articles (articles get edited and re-posted). Forward-collected items use *first-seen* time (`known_at`), never the publisher's claimed time; items seen far too late are kind `late` and excluded.
3. **Direction built in?** "Exports +60% y/y" has a sign; "a tweet" needs a text scorer. Sources without direction are tested for size (|reaction|, volatility), not direction.
4. **Cost and terms?** Free first; unofficial or scraped surfaces are fragile and may break terms; never evade rate limits.

Verification mark: **✔** checked online when this was written · **◐** from general knowledge, check before use.

## 2. Facts verified when the list was written

| Fact | Detail | Source |
|---|---|---|
| X official API is pay-per-use, no free tier | about $0.005 per post read, 3M reads per month cap, the $200 Basic plan retired; full-archive price not found | [X API pricing](https://docs.x.com/x-api/getting-started/pricing) |
| Free X reader on this Mac (`x`, tamnd/x-cli) | read-only; Tier 0 gives a ranked sample of about 100 recent posts per user, no paging, 30 requests per 15 min; Tier 1 (`--guest`) adds a paged archive (depth **not yet measured**); Tier 2 needs browser cookies (search) and is **not used** | tool's own `x tiers` / `x surfaces` |
| GDELT DOC 2.0 supports `domain:`, `sourcecountry:`, `theme:` | but sources disagree on history: rolling 3 months vs 7 years. Our `news` validation assumes timeline modes reach back to 2017; **unconfirmed until the first real run** | [GDELT DOC 2.0](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) |
| Korea 20-day exports, published around the 21st | Oct 1-20, 2026: chip exports +222% to $27.5B, 44.7% of all exports; no free official API found | [Korea Times](https://www.koreatimes.co.kr/economy/20261021/exports-double-in-1st-20-days-of-october-on-robust-chip-shipments) |
| TSMC monthly revenue | on its investor site and as a Form 6-K on EDGAR, roughly the 6th to 10th of each month | [TSMC investor relations](https://investor.tsmc.com/english/monthly-revenue/2025) |
| Bluesky | public Jetstream is free live; history replay is metered | [Jetstream](https://docs.bsky.app/blog/jetstream) |
| Reddit | official API has no historical search; Arctic Shift is the free archive, coverage claims conflict | [Arctic Shift](https://www.github.com/ArthurHeitmann/arctic_shift) |
| FRED | public CSV needs no key, but stalls requests whose User-Agent is a bare tool name | tested here |

## 3. Catalog

### A. Scheduled supply-chain data (direction built in, clean timestamps)
| ID | Source | Aimed at | Access | Status |
|---|---|---|---|---|
| A1 | Korea exports, first 10/20 days and monthly (chips) | memory, semis | customs site / open data ◐; news text ✔ | pending (find a free data route) |
| A2 | TSMC monthly revenue (+ Foxconn, ASE, MediaTek) | AI compute, foundry chain | TSMC site + SEC 6-K ✔ | **code-pending** (SEC contact) |
| A3 | WSTS / SIA global chip sales | semis | SIA releases ◐ | pending |
| A4 | SEMI equipment billings, Japan SEAJ | equipment makers | releases ◐ | pending |
| A5 | DRAM/NAND spot and contract prices (TrendForce, DRAMeXchange public pages) | memory names | public pages ◐ | parked (short history, forward-collect) |
| A6 | China chip imports, Japan equipment exports to China | SMIC, Naura, Tokyo Electron | customs ◐ | pending |
| A7 | Earnings calendar and estimates | all stocks | Finnhub free tier ◐ | pending |

### B. Insider, institutional and positioning flow (free, structured, deep history)
| ID | Source | Aimed at | Access | Status |
|---|---|---|---|---|
| B1 | SEC Form 4 insider trades | US stocks | EDGAR, bulk datasets ◐ | **code-pending** (SEC contact) |
| B2 | 13F holdings, 13D/G | stocks; future cross-holding weights | EDGAR ◐ | pending |
| B3 | FINRA short interest and daily short volume | stocks | public API, no key ✔ | short interest **done** (`ingestion/finra.py`); daily short volume pending |
| B4 | Congress STOCK Act disclosures | tech, defence | House/Senate sites ◐ | pending |
| B5 | CFTC COT, AAII survey, CBOE put/call | market sentiment | free ◐ | pending |
| B6 | VIX term structure, VVIX, SKEW | whole market | yfinance index symbols ✔ | **done** (`config/market_signals.yaml`) |
| B7 | EDGAR 6-K / 20-F for ADRs (TSM, ASML) | ADRs | same pipeline | **code-pending** (SEC contact) |

### C. Attention and crowd sentiment (backtestable, noisy)
| ID | Source | Access | Status |
|---|---|---|---|
| C1 | Wikipedia daily pageviews | official API, from 2015 ✔ | **done** (volatility hypothesis, non-directional) |
| C2 | Google Trends | unofficial library, rate-limited ◐ | pending |
| C3 | Hacker News (Algolia) | free, full history ◐ | pending |
| C4 | Reddit via Arctic Shift | free archive ✔ (coverage unclear) | pending |
| C5 | StockTwits | access tightened ◐ | rejected for now |
| C6 | Bluesky / Mastodon forward collection | Jetstream free ✔ | parked (check key people are there first) |

### D. Key people and analysts (names are brainstorm; accounts not verified; "strong predictor" is a hypothesis to test, not a premise)
| ID | Who | Domain | Route | Status |
|---|---|---|---|---|
| D1 | SemiAnalysis (Dylan Patel) | AI, semis | Substack feed, free posts only | **done** (feed) |
| D2 | Mark Gurman | Apple | Bloomberg paywalled; scoops echoed by Apple sites (E1) | via E1; his X posts via D9a |
| D3 | Ming-Chi Kuo, Jeff Pu | Apple supply chain | X via D9a; Kuo's blog/Medium archive ◐ | pending |
| D4 | Dan Nystedt, Tim Culpan, Doug O'Laughlin | semis, AI | Culpium and Fabricated Knowledge feeds | partly **done** (Substack feeds); X part via D9a |
| D5 | Executives (Nvidia, AMD, Micron, SpaceX, OpenAI) | single names | earnings-call transcripts (free ones ◐), IR pages | pending |
| D6 | Policy: Fed speakers; Truth Social | whole market | Fed site free ◐; Truth Social has no API | Fed pending, Truth Social rejected |
| D7 | Contrarian-pundit experiment | whole market | no clean data | rejected |
| D8 | Chinese outlets: CLS flashes, Xueqiu influencers | A/HK shares | scraping, grey terms | rejected for now |
| D9a | **Free local `x` CLI** reading a user-supplied account list | D1-D6 accounts | Tier 0 forward collection; test `--guest` depth first | pending (needs the account list and the user's OK to test `--guest`) |
| D9b | `xurl` official paid API | same | pay-per-use | not planned |

### E. Vertical media (RSS, forward-collected; some testable through GDELT `domain:`)
| ID | Sources | Domain | Status |
|---|---|---|---|
| E1 | 9to5Mac, MacRumors, AppleInsider | Apple | **done** |
| E2 | Semiconductor Engineering, EE Times, SemiWiki, Tom's Hardware | semis | **done** |
| E3 | TrendForce releases, Focus Taiwan (the tried feed URLs returned 404), DigiTimes (paid) | memory, Taiwan chain | pending: find working feed URLs |
| E4 | Korea Herald, The Elec (done); BusinessKorea, Korea Times, JoongAng | Samsung / SK hynix / memory | partly **done** |
| E5 | SpaceNews, NASASpaceflight, Payload (done); Ars space feed URL 404 | space | **done** |
| E6 | Import AI (done); Hugging Face blog, arXiv daily counts | AI | partly done |
| E7 | Japan: Kyodo, Japan Times; Nikkei Asia paywalled | JP stocks | pending |
| E8 | The Information, Stratechery, Bloomberg, terminals | all | rejected (paid) |

### F. Government and primary announcements (free, authoritative, clear timing)
| ID | Source | Aimed at | Status |
|---|---|---|---|
| F1 | Federal Register rules, BIS export controls ✔ | China chip names, US equipment and chip makers | **done** (`archives:` in `config/feeds.yaml`) |
| F2 | FOMC statements, minutes, speeches | market | pending (needs a text scorer) |
| F3 | USAspending / SAM.gov contracts | space, defence | pending |
| F4 | Launch Library 2, FAA licences, FCC filings | space | pending |
| F5 | Company IR press-release feeds | single names | pending |
| F6a | **cninfo** (CN A-shares, `POST /new/hisAnnouncement/query`, `stock=code,orgId`) ✔ verified 2026-12-01 | CN | **done** (`filings-sync --market CN`). Full history, no key. Many items carry only a date (stamped 00:00 Beijing): stored with `known_at` 23:59 that day to avoid lookahead |
| F6b | **HKEXnews** (`titleSearchServlet.do`, stockId from `prefix.do`, `lang=EN`) ✔ verified 2026-12-01 | HK | **done** (`filings-sync --market HK`). Full history, no key; timestamps are HKT to the minute; the window is split when a page overflows |
| F6c | **EDINET API v2** (`documents.json?date=`, key `Subscription-Key`) | JP | **code-pending**: tested offline only. Needs a free API key (EDINET site > login > sign up with email + SMS MFA > API key screen); then `export MARKET_OPS_EDINET_KEY=...` and run `filings-sync --market JP` |
| F6d | TDnet / JPX timely disclosures | JP | **rejected** for now: HTML only; the machine-readable feed (J-Quants) is a paid add-on |
| F6e | Korea DART, investor Q&A boards | KR/CN | parked |

### G. Infrastructure that turns text into signals
| ID | What | Status |
|---|---|---|
| G1 | Generic RSS/Atom collector, source registry, first-seen `known_at`, `late` rule | **done** (`ingestion/feeds.py`) |
| G2 | Document event study: per (source, ticker) reaction size and drift, FDR | **done** (`validation/doc_events.py`) |
| G3 | Text to ticker by plain rules (aliases, names, cashtags, feed tickers) | **done** (`ingestion/ticker_rules.py`) |
| G4 | Direction scoring (rules baseline, then a free local finance model) | parked until 0.4 |
| G5 | Embedding de-duplication and multi-source corroboration (sqlite-vec is ready) | parked until a corpus exists |
| G6 | Backtest a vertical outlet through GDELT `domain:` | parked until the GDELT history range is confirmed |

## 4. Adding a source in this codebase

| Kind of source | Where it goes |
|---|---|
| RSS / Atom feed | one entry in `private/config/feeds.yaml`; nothing else |
| JSON archive with real publication dates | adapter in `ingestion/` that writes `documents` rows with `kind=archive` and `known_at` = publication time (see `federal_register.py`); entry under `archives:` |
| Scheduled numeric release | store the series in `macro_series`, build the signal like `validation/fred_pipeline.py`, place it on the session after release with `validation/align.to_next_session` |
| Market-wide index series | entry in `config/market_signals.yaml` |
| Per-ticker attention series | like `validation/wiki_pipeline.py`; use `|return|` as the target when direction is not claimed |

Every new signal must also: fix its **sign and target before looking at results**; get a causality test (copy the truncation pattern in `tests/test_causality.py`); be covered by an offline test with a planted effect and one with pure noise; and enter `validate-all` so it is counted in the FDR.

## 5. Open questions
- How far back does `x timeline --guest` page? (decides whether key-people history can be back-filled)
- What is GDELT DOC 2.0's real history range?
- Which free route gives Korea's 10/20-day export figures in machine-readable form?
- Which Substack/blog accounts matter most? (the user supplies the list; validation, not reputation, decides the weights)
