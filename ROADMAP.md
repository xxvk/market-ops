# Roadmap / 路线图

Each stage ships only when its exit criteria hold. Dates are intentionally absent: the data decides the pace, not the calendar.
每个阶段只有在退出标准全部满足时才算完成。这里不写日期:节奏由数据决定,不由日历决定。

| Stage | Theme / 主题 | Status / 状态 |
|---|---|---|
| **0.1** | Weight design and validation / 权重设计与验证 | **Release candidate (0.1.0rc1)** |
| 0.2 | Local CLI pipeline / 本地命令行管道 | Not started |
| 0.3 | Local UI / 本地界面 | Not started |
| 0.4 | Refine on large history / 用大量历史数据打磨 | Not started |
| 0.5 | Cloudflare API / 云端 API | Not started |
| 0.6 | AI-native UI / AI 原生界面 | Not started |

## 0.1 Weight design and validation / 权重设计与验证

Define the three-dimensional weight (source × domain × ticker) and prove, out of sample, which weights deserve to exist. No trading logic.
定义三维权重(信源 × 领域 × 标的),并用样本外验证证明哪些权重值得存在。不写交易逻辑。

- **Done / 已完成**: weight model; walk-forward IC with multiple-testing control; signals from prices, VIX, Polymarket, FRED, EDGAR event study, IPO study; 45-instrument watchlist across US/JP/CN/HK; SQLite store; `validate-all` with a verdict per signal; lookahead audit; CI and line-count gate.
- **Exit criteria / 退出标准**: a clean checkout runs `validate-all` end to end; every signal has a stated verdict (validated, not validated, or insufficient data with a reason); nothing hand-written is presented as validated.
- **Still open / 未完成**: GDELT news tone has no real result yet; per-domain ticker sensitivity needs domain-tagged news; pre/post-market data is still accumulating. See [CHANGELOG.md](CHANGELOG.md) and [TODO/TODO-0.1.md](TODO/TODO-0.1.md).
- **Expected outcome / 预期结论**: mostly "not enough evidence". With thin free data that is an honest result, not a failure.

## 0.2 Local CLI pipeline / 本地命令行管道

Run the whole loop on one ticker from the terminal: collect → weight → aggregate → prediction score with provenance, using validated weights when they exist.
在终端对单个标的跑通完整流程:采集 → 加权 → 聚合 → 带溯源的预测分数,有通过验证的权重时使用它们。

- A scheduler that respects each free source's rate limit (GDELT one request per 5 s, SEC about 10 per second, Yahoo throttling), with retries and no silent data loss.
- Live ingestion for news (Finnhub free tier), social (Reddit) and the other sources listed in `config/sources.yaml`.
- Replay mode: the CLI re-runs a historical sample and must match the 0.1 offline numbers.
- Exit: a regression test comparing live-mode output with the offline validation, and one real rate-limit scenario handled without dropping data.

## 0.3 Local UI / 本地界面

A simple page served locally: prediction score, **why** it has that score (which signal, which weight, how much), VIX and pre/post-market context, and the validation state of each weight so a human can sanity-check it.
本地简单页面:展示预测分数、**为什么**是这个分数(哪个信号、哪个权重、贡献多少)、VIX 与盘前盘后背景,以及每个权重的验证状态,方便人工核查。

- Exit: every number on screen can be traced to a source row and a validation report.

## 0.4 Refine on large history / 用大量历史数据打磨

Widen the universe and the window, recalibrate weights on a rolling basis, and decide which heavier tools earn a place.
扩大标的和时间窗口,滚动校准权重,并决定哪些更重的工具值得引入。

- Estimate per-domain ticker sensitivity from domain-tagged news instead of hand-written values.
- Direction scoring for filings and news text (FinGPT/FinNLP-style models are candidates; a rules baseline first).
- Filings sources for Japan (EDINET), China (cninfo) and Hong Kong (HKEXnews); minute-level news so recency decay and corroboration can finally be tested.
- A larger IPO panel (offer price, greenshoe outcome, first-day price discovery) to look for regularities; the sample is too small today to claim any.
- Cross-ticker holding and correlation weights (the `related` field is reserved but unused), including same-company dual listings.
- Evaluate Qlib (factor combination, backtester) and FinRL (aggregation) only if they beat the plain approach on held-out data.
- Exit: weights recalibrated on a longer window beat the 0.1 weights out of sample, with the same multiple-testing discipline.

## 0.5 Cloudflare API / 云端 API

Put the 0.2 pipeline behind an API on Cloudflare, free tier first.
把 0.2 的管道放到 Cloudflare 上,以免费额度优先。

- Workers for the API and scheduled collection; D1 for structured data (the SQLite schema already matches); R2 for raw text; Queues to decouple rate-limited fetching from processing; Vectorize only once there is a real corpus (check the free quota first; 768 dimensions are enough for headline-level similarity).
- A `D1Store` implementing the existing `Store` interface. **Local SQLite stays a first-class fallback**: the project must run without any cloud account.
- Secrets in Cloudflare secrets and `private/`, never in the repository.
- Exit: the same query returns the same numbers locally and through the API.

## 0.6 AI-native UI / AI 原生界面

Build the front end on an AI-native UI framework and deploy it to Cloudflare or Vercel.
基于 AI 原生 UI 框架开发前端,部署到 Cloudflare 或 Vercel。

- Candidates: OpenUI (thesysdev, framework-agnostic generative UI) and Google's A2UI (agent-driven UI protocol). They are different projects; pick by maturity when this stage starts, not now.
- Exit: the explanation view from 0.3, driven by the 0.5 API, with the validation state always visible.

## Later / 之后

**Execution.** `execution/` is reserved. NautilusTrader (LGPL-3.0, multi-asset) is the candidate for order handling and event-driven backtests; check how its license fits this repository before depending on it. No live trading before there are validated weights and a paper-trading period.
执行层只是预留。NautilusTrader 是订单与事件驱动回测的候选(LGPL-3.0,接入前需确认与本仓库许可证的兼容方式)。在有通过验证的权重和一段模拟盘之前,不做实盘交易。

**Other asset classes.** Futures, derivatives, crypto and commodities follow once the stock pipeline is validated; Polymarket-style event markets are a signal source, not a trading venue here.
期货、衍生品、加密货币、大宗商品在股票管道验证之后再做;Polymarket 这类事件市场只作为信号源,不作为交易场所。

## Principles / 原则

1. **Validate before weighting.** No weight is used because it sounds right.
2. **Free sources first.** Paid APIs only if free data is shown to be the bottleneck.
3. **Signs are fixed before the test.** A strong result in the unexpected direction is a new hypothesis, tested on new data.
4. **Public code, private values.** Examples are public; your watchlist, tuned weights, reports and secrets stay under `private/`.
5. **Honest reporting.** "Not enough evidence" is a valid and common verdict.
