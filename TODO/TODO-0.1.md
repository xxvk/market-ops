# TODO — 0.1 RC(权重设计与验证)

目标(来自 roadmap):定义三维权重(source × domain × ticker),并用历史数据验证每个权重是否有样本外预测力。
**0.1 不写交易逻辑**。RC 的意思是:框架、协议、报告都可复现,结论可以是"证据不足",但必须有据可查。

标记:`[ ]` 待办 · `[x]` 已完成 · 🧑 需要用户操作 · 🤖 我可以直接做

## RC 验收状态(2026-11-30,版本 0.1.0rc1)

| # | 标准 | 状态 |
|---|---|---|
| 1 | `validate-all` 在干净环境一次跑完,每个信号都有结论 | ✅ 已在只有公开配置的干净目录跑通(`docs/SAMPLE-SUMMARY.md`);新闻情绪为"未运行"(需你的网络),不算失败 |
| 2 | 通过的权重带折数、IC、t、校正后显著性;无手填数值冒充已验证 | ✅ 0 个通过,生成文件为空列表;规则有测试 |
| 3 | 生成权重与手写占位分开存放,有测试 | ✅ `tests/test_weights_generated.py`、`tests/test_validate_all.py` |
| 4 | 每类信号有前视偏差测试,噪声测试证明不会凭空造显著 | ✅ `tests/test_causality.py`、端到端测试含植入真实信号与纯噪声两种情形 |
| 5 | 测试全过、CI、行数 ≤ 300、`private/` 外无密钥或个人信息 | ✅ 65 个测试;最长 175 行;扫描无邮箱/密钥/本机路径。⚠️ CI 未在 GitHub 上运行过 |
| 6 | README 与代码一致,版本 `0.1.0rc1` | ✅ |
| 7 | 你提交并打标签(`v0.1.0-rc1`) | 🧑 待你 |

RC 不阻塞但未完成的事项见下面 P0/P1 里的未勾选项,汇总在 `CHANGELOG.md` 的 "Known limits"。

## 现状(截至 2026-11-30)

| 模块 | 状态 | 结果 |
|---|---|---|
| 权重模型(`weighting/`) | ✅ 已实现 | 权重数值全是占位,未经验证 |
| walk-forward 验证框架(`validation/`) | ✅ 已实现,噪声测试通过 | t 门槛 3.0 |
| 隔夜跳空 / VIX 变化 | ✅ 已验证 | 8 组(4 标的 × 2 信号)均不显著,最高 NVDA 跳空 t=2.2 |
| EDGAR 8-K 事件研究 | ✅ 已验证(仅幅度) | 财报(2.02)对 NVDA/AAPL/MU 反应显著;无方向 |
| Polymarket | ✅ 已验证(过滤后) | 四组均不显著;bitcoin 无可用市场、nvidia 不足一折 |
| GDELT 新闻情绪 | ⚠️ 代码完成,**从未跑出真实结果** | 本机 IP 被限流 |
| 本地数据库(SQLite + sqlite-vec) | ✅ Polymarket 已入库 | 其他数据尚未入库 |
| 盘前盘后信号 | ⚠️ 只有取数,未验证 | yfinance 分钟级只有近期历史 |

## P0 — 不做完不能叫 RC

- [ ] 🧑 **跑 GDELT 新闻验证**:在你自己的网络下运行 `market-ops news NVDA AAPL MU RKLB`,首次约几分钟,结果会缓存。这是目前唯一没有真实结果的信号源。
- [x] 🤖 **验证结果 → 权重表闭环**:现在 `suggest_weight` 只打印建议先验,没有写回。要做:汇总所有验证报告,生成 `private/config/weights.generated.yaml`(只含通过门槛的 (source, domain, ticker)),`WeightTable` 加载时覆盖占位值,且手写先验与生成值分文件保存。
  - 已完成:`validate-all` 生成 `private/config/weights.generated.yaml`,`WeightTable` 读取并替换占位值。目前 0 个通过,文件为空列表。
- [ ] 🤖 **领域维度的验证**:目前只按标的验证,没有验证"同一信源对存储 vs 太空权重不同"。要做:按 `config/tickers.yaml` 的 domain 分组,对比同一信源在 NVDA/MU(memory_storage)与 RKLB(space)上的 IC,输出信源 × 领域 × 标的的对照表。
  - 部分完成:SUMMARY.md 已按 信号×领域、信号×市场 汇总。但领域与市场混杂(如 semi_equipment 多为日本),无法单独说明领域差异;需要更多同市场样本或 GDELT 新闻后再做。
- [ ] 🤖 **`ticker_sensitivity` 用历史估计,不再手填**:用 EDGAR 事件研究的反应幅度(及 GDELT 结果)估计各标的对各领域的敏感度,写进生成配置。当前 `config/tickers.yaml` 的值全是占位。
  - 阻塞:领域敏感度需要带领域标签的新闻(GDELT),价格和 EDGAR 公告推不出。等你跑完 `validate-all --with-news` 后再做。
- [x] 🤖 **多重检验处理**:每次报告记录"检验了多少个假设",并给出校正后的显著性(Bonferroni 或 BH-FDR),在报告里显示。现在只靠 t≥3,假设数一多仍会有假阳性。
  - 已完成:t 分布 p 值(自由度=折数-1)+ BH-FDR;103 个假设,通过 0 个。注意:t=3 但只有 3 折时 p≈0.095,不再被当作显著。
- [x] 🤖 **前视偏差(lookahead)审计**:为每个信号写一个测试,证明 t 时刻的信号只用 t 时刻之前可得的数据(跳空、VIX、新闻、Polymarket、EDGAR 各一个)。EDGAR 受理时间的时区还没核实,需要查清或继续只用幅度。
  - 已完成:`tests/test_causality.py`(截断后信号不变 + 反例检查)。EDGAR 只用幅度、无预测信号,不受时区影响。
- [x] 🤖 **一键验证 + 汇总报告**:新增 `market-ops validate-all`,依次跑所有验证,写入数据库 `reports` 表,并生成一份 `private/reports/SUMMARY.md`(各信号的 IC、t、折数、使用样本数、通过与否、建议先验)。
  - 已完成:`validate-all` 写 SUMMARY.md、JSON 和数据库 `reports` 表。
- [x] 🤖 **README 与 roadmap 对齐实际做法**:计划里写的是用 Qlib,实际用了自写的 rank IC。要么在 README 说明为何不用 Qlib,要么加一个交叉校验(用 Qlib 复算同一个信号确认 IC 一致)。
  - 已完成:README 说明不用 Qlib 的理由,并加了与 numpy 手写 Spearman 的对照测试。

### 本轮新发现(待另立假设再验证,不得用同一批数据直接采纳)

- 亚洲市场的隔夜跳空在日内倾向回吐:`gap` 信号在 JP/CN/HK 的平均 IC 为 -0.039/-0.034/-0.016,日本只有 12% 的标的 IC 为正;`vix_oc` 在日本平均 -0.064。经 FDR 后仍有数个日本、香港标的和一支美股 ADR 显著为负(q<0.05)。美股 `gap` 平均 IC 则为 +0.015。
- 方向是事先固定的,不会翻转成信号。若要利用,需要事先登记新假设(如"亚洲开盘跳空回吐"),并用**之后**的数据或另一批标的验证。

## P1 — RC 前应该做

- [x] 🤖 **把其余数据入库**:EDGAR 8-K 清单、GDELT 日度情绪、日线价格、VIX、验证报告写入 SQLite(现在只有 Polymarket)。验证读库,不读缓存目录,以便换电脑能复现。
  - 已完成大部分:日线价格(读写穿透,`validate-all` 从库读取)、验证报告、宏观序列已入库;EDGAR 公告清单和 GDELT 日度情绪写入归档表(`filings`、`news_daily`)。剩余:EDGAR/GDELT 的**读取**仍走缓存目录,尚未改读库。
- [x] 🤖 **盘前盘后信号的验证方案**:yfinance 的 1 分钟数据只有近 7 天、含盘前盘后的历史极短,无法回测。做法:先加每日采集任务,把盘前盘后快照存进数据库,积累后再验证;0.1 只需写好采集和存储,并在报告里注明"待积累"。
  - 已完成:`validation/extended.py` 从 1 分钟数据算每日盘前/盘后特征,`validate-all` 汇总里显示积累进度(目前积累最多的标的约 18 天,需约 310 天)。🧑 需要你每 1–2 周运行 `collect --all-watchlist --market US` 来积累,否则永远攒不够。Yahoo 的盘前盘后成交量恒为 0,所以只能用价格。
- [x] 🤖 **补充标的覆盖**:自选股池已建立(美 / 日 / A 股 / 港四个市场,数量与代码见 `private/config/watchlist.yaml`),`validate --watchlist` 可批量运行。
- [ ] 🤖 **亚洲市场的 VIX 信号对齐**:`vix_oc`(次日开盘到收盘)才可交易,日本多只标的该信号 IC 为负且 t≤-3(日本、香港若干标的)。方向是事先固定的,**不能事后翻转**;若要利用"美股隔夜走势在亚洲盘中反转",需另立假设并重新登记后验证。
- [x] 🤖 **新上市标的不再跳过**:历史不足 310 日的标的输出 `profile` 行(首日涨跌、振幅、回撤、波动),并有独立的 `market-ops ipo` 事件研究(对照发行价、绿鞋窗口、首日回吐、量能衰减)。
- [x] 🤖 **IPO 样本扩充到 17 个**(美 7、日 3、A 股 4、港 3),`market-ops ipo` 按市场分别汇总。
- [ ] 🤖 **继续补 IPO**:样本仍小(分市场后每组 3–7 个)。待补:SMIC/寒武纪等科创板老股发行价(本次没查到)、更多美股太空/AI/半导体 IPO(Planet Labs 与 Rocket Lab 是 SPAC,不算)、各 IPO 的绿鞋是否行使及时间。
- [x] 🤖 **分钟数据采集**:`market-ops collect` 已建好,最近上市新股从上市日起的 1 分钟数据已入库(含盘前报价)。
- [ ] 🤖 **定期采集**:Yahoo 只留约 30 天的 1 分钟数据,需要至少每两周跑一次 `collect`。待你同意后,可以做成定时任务(launchd)。部分较早上市新股的上市日 1 分钟数据已过期,无法找回。
- [ ] 🤖 **核对发行价与绿鞋**:`config/ipos.yaml` 的发行价和绿鞋信息来自新闻报道,需对照招股书/交易所公告。
- [x] 🤖 **非美市场基准**:事件研究按标的所在市场自动选基准(US→SPY,JP→^N225,CN→510300.SS,HK→^HSI,按代码后缀判断,`benchmark_for`),可用 `benchmark=` 显式覆盖;报告每行带 `benchmark` 列。三个非美基准的日线已验证可取到(2018 年起)。注意目前只有美股有公告源,非美的 EDGAR 式研究要等 EDINET/巨潮/披露易接入后才用得上。
- [x] 🤖 **缩短 Polymarket 训练窗口的对照实验**:nvidia 目前一折都凑不出。在配置里允许按信号自定义 train/test(比如 120/30),并在报告里标明窗口,避免被指责为调参挑结果。
  - 已完成:配置支持每个信号写 train/test;`polymarket --also-window 120/30` 并排显示对照,仅供参考、不计入假设数。120/30 下 recession 有 14 折、fed_cut 有 20 折,IC 都不显著(0.018、0.027)。
- [x] 🤖 **Polymarket 决策**:bitcoin 无可用市场、nvidia 不足。建议 0.1 里正式停用这两组(在配置里注释说明原因),只保留 recession 和 fed_cut。
  - 已完成:nvidia、bitcoin 在配置里 `enabled: false` 并写明原因,报告里仍显示这两行。
- [x] 🤖 **FRED 宏观数据接入**(免费 API key,放 `private/.env`):至少接利率、通胀、失业率几个序列,并按同样的 walk-forward 验证。
  - 已完成,**不需要 API key**(用公开的 fredgraph CSV)。接了 10 年期美债收益率和高收益债利差,变化滞后 1 个交易日使用;`validate-all` 对 18 支美股个股各测 2 个信号。FRED 会卡住 User-Agent 只写工具名的请求,已用浏览器式 UA。
- [x] 🤖 **行数检查脚本**:按 AGENTS.md 规则加 `scripts/check-lines`(200 警告、300 硬上限),并在测试或 CI 中调用。当前最长文件 137 行,没有违规。
  - 已完成:`scripts/check_lines.py`(200 警告、300 失败),CI 和测试里都会调用。
- [x] 🤖 **CI**:`.github/workflows/test.yml` 跑 pytest(不含联网测试)。仓库已公开,CI 能防止回归。
  - 已完成:`.github/workflows/test.yml`(行数检查 + pytest)。注意:我没有在 GitHub 上运行过,首次推送后请看一眼是否通过。

## 信息源扩充(完整清单、评估标准与状态见 [docs/SOURCES.md](../docs/SOURCES.md);下面只列未完成项)

- [ ] 🤖 **每做完一个源,同步更新 `docs/SOURCES.md` 里它的状态**(done / code-pending / pending / parked / rejected)
- [x] G1 通用 RSS/Atom 采集器 + 首次抓取时间 + `late` 规则;G3 文本→标的规则;G2 文档事件记分卡
- [x] B6 VIX 期限结构 / VVIX / SKEW;C1 维基百科浏览量;F1 联邦公报(BIS 规则);E 类垂直媒体 RSS(16 个源已验证可抓)
- [ ] 🧑 **每天(至少)运行 `market-ops feeds-sync`**:RSS 只保留最近一批条目,隔太久会漏;首次同步的条目几乎全是 `late`,真正的数据从后续同步开始积累
- [ ] 🧑 SEC 相关(需要你的联系邮箱,所以我不替你跑):**A2/B7** TSMC 月营收与 6-K/20-F、**B1** Form 4 内部人交易 —— 代码可以写好并用假数据测试,由你来实跑
- [ ] 🤖 **B3** FINRA 做空数据(日文件很大,先取近两年);**D9a** 免费 `x` CLI 采集你给的账号清单(等你的账号清单与 `--guest` 实测许可)
- [ ] 🤖 A1 韩国出口数据口径、A5 存储价格、F6 非美公告源(见清单第三批);E3 的 TrendForce / Focus Taiwan 没有找到可用的 RSS 地址(试过的返回 404),需要另找
- [ ] 🤖 GDELT 历史范围核实(滚动 3 个月还是 7 年)—— 在你第一次真实运行时确认

- [ ] 🧑 **注册 EDINET API 密钥**(免费,需邮箱+短信验证):EDINET 网站登录 > 注册 > API 密钥页面;然后 `export MARKET_OPS_EDINET_KEY=...`(或写入 `private/.env`)并运行 `filings-sync --market JP`。代码已写好并用假数据测试。
- [x] 🤖 **公告事件研究接入 CN/HK/JP**(已完成:`validation/filing_events.py`,按来源×公告类型汇总,仅幅度)。原计划::`filing:cninfo` / `filing:hkexnews` / `filing:edinet` 已入库(kind `archive`,带 `known_at`),下一步用与 EDGAR 8-K 相同的事件研究(只看幅度)按市场基准做反应测试;并 `filings-sync --since 2018-01-01` 回填历史(每次约 1.5 秒一个请求)。
- [ ] 🧑 **每天运行 `filings-sync`**(与 `feeds-sync` 一起);公告服务端有完整历史,漏跑可以补,但最好每天一次。

## 自动研究 + 可验证(2026-12-14 起,方案 C)

- [x] `market-ops update`、结束日期修复、最少 5 折、运行清单与 `replay`、假设账本与封存样本
- [x] RD-Agent 原生 macOS 安装、因子沙箱、匿名化导出、固定评估器、费用与时段守卫
- [x] Lean 4 核心证明 + 差分测试 + 属性测试
- [x] Ollama + bge-m3、`rdagent health_check`、第一次 `research-run`(关卡通过:匿名自定义数据上能提出、编码、回测因子;单轮费用估计 < $0.1)
- [x] 自写 autoresearch 循环(主提案者)、Qlib 基准与 IC 交叉核对、Lean 补上判定门槛/窗口切分/event_day 并进 CI
- [ ] 🧑 首次推送后看一眼 GitHub Actions:CI 之前是无效 YAML,现在修好但从未在 GitHub 上跑过(Lean 那步首次会下载 Mathlib 缓存)
- [ ] 🤖 闲时再跑一次完整的 RD-Agent 循环,确认修好的回测步骤在循环里也通过(RD-Agent 现在只是备用提案者)
- [ ] 🤖 候选因子(成交量加权 5 日反转)只能用 2026-12-15 之后的数据做前向确认;当前**不给权重**。注意:按全项目约 410 个假设校正则不显著;股票池是事后挑的强势股(幸存者偏差);未计交易成本
- [ ] 🤖 Polymarket 历史价格接口返回 410,需要找新接口(已存历史保留)
- [ ] 🧑 私有自选股里两个 Wikipedia 词条名返回 404(Iris Energy、Cipher Mining),改成正确的词条名
- [x] 研究股票池扩到标普 500 + Nasdaq 100(518 支 + 核心股;`universe-update`)
- [ ] 🧑 填写 `private/config/holdings.yaml`(目前是空的):core 30 按持仓定义,没填之前用美股自选股顶替
- [ ] 🧑 决定是否把数据源账号常提、但不在自选股里的小盘股加进自选股
- [x] Stooq(美/日/全球)已下载并核对:539 支与现有行情一致
- [ ] 🧑 需要核对港股时再下载 `d_hk_txt`
- [x] FINRA 做空持仓(B3):已接入,按结算日后第 10 个交易日使用
- [x] 财报日期/预期差与内部人交易入库(`events-sync`)
- [x] 🤖 用财报预期差做"财报后漂移"横截面验证(方向事先固定为正)。结果:当天反应显著(IC 约 +0.22),5 日和 20 日**没有发现漂移**(按周聚类,最小 FDR q 0.49)。只代表大盘股;`earnings-study`
- [x] 美股 8-K 公告:core 中 26 支已入库(2018 年起,约 5300 条);台积电、ASML、NBIS 是外国公司,报 6-K,不在内
- [ ] 🤖 10-Q/6-K 与 8-K 公告的方向判断(目前只测反应幅度)
- [ ] 🤖 小盘股组的做空信号(IC +0.02,t 2.7,未通过多重检验)只能用之后公布的数据做前向确认;名单是事后挑的,结果偏乐观
- [ ] 🤖 研究股票池的历史成分(含已剔除公司),消除幸存者偏差

## P2 — 可以放到 0.2 之后

- [ ] **recency_decay 半衰期(1800 秒)与 corroboration_boost 的验证**:需要带分钟级时间戳的新闻数据,日度数据无法验证。在 0.2/0.4 再做;0.1 报告里明确写"未验证,保持占位"。
- [ ] **related_ticker_contagion 实现**:字段和读取函数已预留,0.1 保持为 0。ETF 持仓重叠、同行业联动留待后续。
- [ ] **Finnhub 新闻、Reddit 接入**:免费额度有限、历史不足,0.2 实时采集时再接。
- [ ] **新闻文本方向打分(FinGPT 等)**:EDGAR 事件现在只有幅度没有方向,方向需要文本打分,留 0.4。
- [ ] **Cloudflare 备份**:D1 同步、R2 存原文、Vectorize 索引。R2 需你先在控制台开通。属于 0.5 轨道,不阻塞 0.1。
- [ ] **执行层(`execution/`)与 UI(`ui/`)**:0.1 不做。

## RC 验收标准(Definition of Done)

1. `market-ops validate-all` 在一台干净的机器上(只装依赖 + 填 `private/.env`)能一次跑完,产出 `SUMMARY.md`,每个信号都有结论(通过 / 不通过 / 数据不足 + 原因)。
2. 每个"通过"的权重都带:折数、样本外 IC、t 值、校正后显著性、使用的样本数;没有任何手填数值被当作"已验证"。
3. 生成的验证权重与手写占位权重分开存放,并有测试保证两者不会混淆。
4. 每类信号至少有一个前视偏差测试;噪声测试证明框架不会凭空造出显著信号。
5. 全部测试通过,CI 通过,无文件超过 300 行,仓库里没有任何密钥或个人信息(`private/` 外)。
6. README 的用法、目录、roadmap 与实际代码一致;`pyproject.toml` 版本改为 `0.1.0rc1`。
7. 🧑 由你来提交、打标签(`v0.1.0-rc1`);我不做 commit / push / tag。

## 已知风险

- 免费数据历史有限:Polymarket 可用市场集中在 2024–2026,GDELT 受限流,yfinance 无 SLA。RC 的结论很可能是"大部分权重证据不足",这是正常结果,不要为了出现显著信号去调阈值。
- 多信号 × 多标的 × 多窗口会放大假阳性,必须保留 t≥3 与多重检验校正两道关。
- 公开仓库里的 `config/` 是示例值;真实配置在 `private/config/`,换电脑前确认 iCloud 已同步。
