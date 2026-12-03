# Task 3 Sharpe Ratio 方法论文档

生成时间：2026-11-15
项目根目录：`D:\虚拟C盘\投资project`

## 1. 统一口径

两种 Regime 方案（A / B）使用**同一份**月度无风险利率（`Monthly_Risk_Free_Rate.csv`），
同一套资产收益（原 Excel Monthly Panel 的 ETF 月度收益率），同一估计窗口与计算口径。

### 1.1 无风险利率

    Rf_monthly = Annualized_Yield_Percent / 1200

基于 1M Treasury Yield 的月度**近似**无风险收益率，非精确国债持有期总收益。

### 1.2 资产收益与无风险利率的月份一致性

决策日 `m` 月末时：
- `m` 月无风险利率月度均值**尚未完整**（DGS1MO 月均须待月结束后才可得）；
- 为保持"资产收益与无风险利率月份一致"且"决策日可得"，统一取 **m-1 月**：

    Excess_Return(m-1) = ETF_Monthly_Return(m-1) - Rf_monthly(m-1)

### 1.3 年化 Sharpe

    Monthly Excess Return = ETF Monthly Return - Monthly Risk-free Rate
    Annualized Sharpe Ratio = sqrt(12) × Mean(Excess Return) / Std(Excess Return)

- 均值 / 标准差基于估计窗口内的月度超额收益；
- 标准差为样本标准差（ddof=1）。

### 1.4 资产表现估计窗口

**方案 A 正式采用 `EST_WINDOW = 60` 个月（Rolling 60 Months）**（用户 2026-11-15 确认）。

> 原默认 36 个月为 Agent 自行设定、非课程要求。经 Rolling36 / Rolling60 / Expanding 三窗口对比分析
> （见 `EstWindow_Comparison.md`），项目组确认采用 Rolling 60 Months：
> 样本覆盖优于 Rolling36、前两名稳定性可接受（vs Rolling36 一致率 62.6%）、
> 避免短窗口过拟合。Expanding 虽全覆盖但前两名与 Rolling 仅约 1/3 一致、平均 Sharpe 最低，未采用。
> 方案 B 待后续开展时另行商定窗口。

## 2. Regime 分类（阈值规则）

Regime 四象限（Growth × Inflation 相对阈值高低）：

| 增长 \ 通胀 | 低通胀 | 高通胀 |
|---|---|---|
| 高增长 | Expansion | Overheating |
| 低增长 | Slowdown | Stagflation |

信号：原 Excel `Growth signal (t-2)` / `Inflation signal (t-2)`（宏观同比滞后 2 个月，决策日可得）。

### 2.1 方案 A — 固定阈值

- 阈值：**2005-2012 校准期** PIT 数据的中位数（过去-only 规则）。
  - Growth 阈值 = 0.025075（校准期中位数）
  - Inflation 阈值 = 0.027540
- 2013-2025 阈值**不再改变**。
- 每个月根据截至当时的**历史同类 Regime** 资产表现更新排名。

### 2.2 方案 B — 滚动阈值

- 阈值：**过去 48 个月** PIT 数据的中位数（过去-only，不含当月），每月重新计算。
- 每月用**当期阈值**重新分类估计窗口内的历史 Regime。
- 根据当时可获得的历史收益重新计算各资产 Sharpe。

### 2.3 阈值规则说明

两者均为"过去-only"规则（只用决策日之前可得数据），符合 Guide 要求。
方案 A 固定、方案 B 滚动。中位数为默认规则；如项目组商定其他（如均值），仅需调整 `thresholds_a/b`。

## 3. 各 Regime 样本数量

对每个回测期决策月（2013-01-01 – 2025-12-01），
统计过去 `EST_WINDOW = 60` 个月落入各 Regime 的月份数（方案 A 详见 `PlanA_Rolling60_Samples.csv`）。

**不足判定**：某 Regime 样本数 < `MIN_REGIME_SAMPLES = 12` 个月 → 标记 `insufficient = True`。

**不足标记的处理**：标记后**不擅自填充或编造**该 Regime 的 Sharpe；在结果中保留 `insufficient=True` 标记，
由使用者决定是否剔除该 Regime 或延长估计窗口。

### 3.1 样本不足统计摘要

| 方案 | Expansion 不足月数 | Overheating 不足月数 | Slowdown 不足月数 | Stagflation 不足月数 |
|---|---|---|---|---|
| A（Rolling60，正式） | **70** | **140** | **0** | **117** |
| B（暂不开展，待定） | — | — | — | — |

> 注：方案 A 采用 Rolling 60 Months，回测期共 156 个决策月。
> 固定校准阈值（2005-2012 中位数）下，2013-2025 增长整体低于阈值（均值 0.0037 vs 阈值 0.0251，
> 仅 23% 月份高增长），故 Expansion/Overheating 样本天然稀少。这是数据事实，非计算错误；如实标记，不填充。

> 完整逐月明细见 `PlanA_Rolling60_Samples.csv`（方案 A 正式输出）。
> 方案 B 待后续开展时另行生成，本文档暂不统计。

## 4. 交付物清单

| 文件 | 内容 |
|---|---|
| `Monthly_Risk_Free_Rate.csv` | 月度无风险利率（年化%、月度小数、来源、公式、说明） |
| `Regime_Sample_Counts.csv` | 两种方案逐决策月各 Regime 样本数与不足标记（支撑数据） |
| `Risk_Free_Rate_Audit.md` | 无风险利率核对与构建审计 |
| `Task3_Sharpe_Methodology.md` | 本方法论文档 |

## 5. 范围说明

- **本次未运行最终投资组合回测**（未计算组合权重 / 净值 / 绩效）。
- **未修改原始 Excel**（`Investments_数据集.xlsx` 只读）。
- Regime 样本数与不足标记为方法论文档支撑数据，供后续 Task 4 回测直接引用。
