# market-ops

[English](README.md) · [中文](README.zh-CN.md) · [路线图](ROADMAP.md) · [使用指南(英文)](docs/GUIDE.md) · [信息源清单(英文)](docs/SOURCES.md) · [更新日志](CHANGELOG.md) · [交接说明(英文)](HANDOFF.md)

一个**由公开信息驱动的市场预测研究系统**:公开信息在市场中传播,影响价格;每个信号按 **(信源 × 领域 × 标的)** 加权,并且**权重必须先通过历史上的样本外验证才被采用**。先做股票(美国、日本、中国大陆、香港),再扩展到期货、加密货币和大宗商品。只用免费数据源。

> **当前状态:0.1.0rc1。** 权重模型、验证流程和报告已就绪。**目前没有任何信号通过验证**,所有权重仍是占位值。这是研究代码,**不构成投资建议**,也不会下任何订单。

## 为什么做这个

价格会对信息作出反应,但信源的可信度和相关性并不相同:存储芯片的新闻对存储厂商的影响比对手机厂商大,监管公告的分量也比一条推文重。market-ops 不靠拍脑袋定权重,而是用历史数据估计,并拒绝使用经不起检验的东西:

- walk-forward 秩相关(IC)验证(250 天训练 / 60 天测试),只看没见过的窗口;
- t 分布 p 值,并对**所有**检验过的假设做 Benjamini-Hochberg FDR 校正;
- 信号方向事先固定(显著为负的 IC 只会被报告,绝不会被翻转成信号);
- 每个预测信号都有前视偏差测试,另有植入真实信号的端到端测试。

## 快速开始

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev,vec]"
.venv/bin/python -m pytest
.venv/bin/python -m cli.main validate-all      # 生成 private/reports/SUMMARY.md
```

运行结果样例见 [docs/SAMPLE-SUMMARY.md](docs/SAMPLE-SUMMARY.md)。所有数据源都免费且不需要密钥;SEC 要求在请求头里声明联系方式(环境变量 `MARKET_OPS_SEC_UA`,详见使用指南)。

## 项目结构

| 目录 | 内容 |
|---|---|
| `weighting/` | `信源先验 × 标的敏感度 × 时效衰减 × 多源印证`;通过验证的先验会替换占位值 |
| `validation/` | walk-forward IC、多重检验控制、事件研究(EDGAR 8-K、IPO)、汇总报告 |
| `ingestion/` | yfinance、EDGAR、GDELT、Polymarket、FRED、分钟线采集器 |
| `storage/` | SQLite 存储,表结构兼容 Cloudflare D1;可选 sqlite-vec |
| `aggregation/` | 加权信号 → [-1, 1] 的预测分数,附每个信号的贡献 |
| `config/` | 公开的示例配置(自选股、信源、标的、Polymarket、FRED、IPO) |
| `private/` | **已被 git 忽略**:你的真实配置、数据库、报告和密钥 |

已有信号:隔夜跳空、VIX 变化及 VIX 期限结构/VVIX/SKEW(收盘到收盘;非美市场用次日开盘到收盘)、GDELT 新闻情绪、Polymarket 概率变化、FRED 利率与信用利差变化、8-K 公告反应幅度、维基百科浏览量(注意力)、文档反应(RSS 垂直媒体、联邦公报规则)、IPO 相对发行价的表现、盘前盘后(正在采集,暂不能检验)。

## 公开示例与私有数值

`config/` 放示例默认值。你调好的真实数值放进 `private/config/`(文件名相同),同名文件会覆盖公开版本。报告、数据库和密钥也都在 `private/` 下,永远不会被提交。可用环境变量 `MARKET_OPS_PRIVATE_DIR` 改变私有目录位置。

## 如实说明的局限

免费数据很单薄:yfinance 是非官方的,Yahoo 只保留约 30 天的 1 分钟数据,Polymarket 历史是日线且很短,GDELT 有限流。第一次完整运行(139 个假设)没有任何信号通过,这是严格检验的预期结果,不是 bug。RC 的完整局限见 [CHANGELOG.md](CHANGELOG.md)。

## 参与与许可

提交前请运行 `python scripts/check_lines.py` 和 `pytest`;单个文件保持在 300 行以内。许可证为 Apache-2.0,见 [LICENSE](LICENSE)。第三方数据遵循各自提供方的条款。
