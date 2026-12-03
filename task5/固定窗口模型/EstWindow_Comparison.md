# 方案 A 资产表现估计窗口比较分析

生成时间：2026-11-15
项目根目录：`D:\虚拟C盘\投资project`

## 0. 结论摘要（供决策）

- **Expanding（从 2005 起逐步纳入）是唯一能保证全部 4 种 Regime 都有足够样本的窗口**；
  三种窗口中只有它让 Overheating 在任何决策月都不缺样本。
- 但 Expanding 的前两名资产与 Rolling36 / Rolling60 的**一致率仅 31% / 35%**，
  且平均前两名 Sharpe 显著更低（rank1 均值 1.14 vs Rolling36 的 1.63），
  因为它混合了跨越 20 年的不同宏观状态，稀释了"同类 Regime 内"的资产表现信号。
- **Rolling 窗口（36 / 60）在样本充足时前两名更稳定**：Rolling36 vs Rolling60 一致率 62.6%，
  且 Stagflation 达到 90.6%。但 Rolling36 下 Overheating 全程无足够样本（有效月 0）。
- **推荐主模型**：以 **Rolling 60 为默认**（在"样本足够"与"窗口不过长"之间折中），
  **对样本不足的 Regime 保留 insufficient 标记、不填充**；若项目组接受样本更少，
  可用 Expanding 保证全覆盖，但需接受资产排名稳定性下降。

> **重要**：本分析仅用于比较三种估计窗口，**未修改任何正式参数**（`EST_WINDOW` 仍为 36，
> 固定阈值仍为校准期中位数），**未运行 Task 4 回测**。本报告为待商定的模型设计参数研究。

---

## 1. 分析设定

- **方案 A**：固定阈值 = 2005-2012 校准期（96 个月）中位数
  - Growth 阈值 = 0.025075，Inflation 阈值 = 0.027540（**未修改**）
- **决策日**：回测期 2013-01 至 2025-12 每月初（156 个决策月）
- **可得性原则**：决策日 m，资产收益与无风险利率统一取 m-1 月（月均值完整可得）
- **Regime 分类**：原 Excel `Growth signal (t-2)` / `Inflation signal (t-2)`
- **Sharpe**：`sqrt(12) × Mean(Excess)/Std(Excess)`，样本标准差 ddof=1
- **样本不足标记**：某 Regime 样本数 < 12 个月 → 标记 insufficient，不填充 Sharpe

### 三种估计窗口

| 窗口 | 定义 |
|---|---|
| Rolling36 | 决策日前 36 个月（含）的已实现数据 |
| Rolling60 | 决策日前 60 个月（含）的已实现数据 |
| Expanding | 从 2005-01 起，逐步纳入截至当前决策日已实现的数据 |

---

## 2. 各 Regime 样本数量（决策月 × 窗口 × Regime）

完整逐月明细见 `EstWindow_RegimeSamples.csv`。下表为全回测期（156 决策月）的样本数均值与有效 Sharpe 月数：

| 窗口 | Regime | 决策月数 | 平均样本数 | 有效 Sharpe 月数 | 样本不足月数 |
|---|---|---|---|---|---|
| Rolling36 | Expansion | 156 | 7.2 | 39 | 117 |
| Rolling36 | Overheating | 156 | 4.1 | **0** | 156 |
| Rolling36 | Slowdown | 156 | 18.3 | 116 | 40 |
| Rolling36 | Stagflation | 156 | 6.4 | 32 | 124 |
| Rolling60 | Expansion | 156 | 13.5 | 86 | 70 |
| Rolling60 | Overheating | 156 | 6.4 | 16 | 140 |
| Rolling60 | Slowdown | 156 | 31.9 | 156 | 0 |
| Rolling60 | Stagflation | 156 | 8.2 | 39 | 117 |
| Expanding | Expansion | 156 | 43.0 | 156 | 0 |
| Expanding | Overheating | 156 | 26.5 | 156 | 0 |
| Expanding | Slowdown | 156 | 71.1 | 156 | 0 |
| Expanding | Stagflation | 156 | 32.9 | 156 | 0 |

**关键观察**：

- **Expanding 全覆盖**：4 种 Regime 均无样本不足（有效 Sharpe 月 = 156 × 4）。
- **Rolling60 部分覆盖**：Slowdown 全覆盖；Expansion 86 个月有效；Overheating / Stagflation 仍大量不足。
- **Rolling36 覆盖最差**：Overheating 全程 0 个有效月（156 个月全部样本 < 12）。

**原因**：2013-2025 增长整体低于校准阈值（均值 0.0037 vs 阈值 0.0251），
高增长 Regime（Expansion / Overheating）自然稀少；窗口越短，同类 Regime 样本越少。

---

## 3. 六种 ETF 的 Sharpe Ratio

完整逐月明细见 `EstWindow_Sharpe.csv`。下表为各窗口按 Regime 汇总的**平均 Sharpe（跨有效决策月、跨 6 资产）**：

| 窗口 | Expansion | Overheating | Slowdown | Stagflation |
|---|---|---|---|---|
| Rolling36 | 1.28 | —（无有效样本） | 0.42 | 1.01 |
| Rolling60 | 1.09 | 0.75 | 0.45 | 1.12 |
| Expanding | 0.98 | 0.81 | 0.52 | 0.88 |

**观察**：Expanding 的平均 Sharpe 普遍偏低，反映其混合了长期不同宏观状态、信号被稀释；
Rolling36 的 Sharpe 偏高但样本太少、不可靠。

---

## 4. 资产排名与前两名选择稳定性

### 4.1 跨窗口一致率（前两名完全一致比例）

| 对比 | 有效决策月 | 完全一致率 |
|---|---|---|
| Rolling36 vs Rolling60 | 187 | **62.6%** |
| Rolling36 vs Expanding | 187 | 31.0% |
| Rolling60 vs Expanding | 297 | 34.7% |

### 4.2 按 Regime 的前两名一致率（Rolling36 vs Rolling60）

| Regime | 有效决策月 | 完全一致率 |
|---|---|---|
| Expansion | 39 | 53.8% |
| Overheating | 0 | — |
| Slowdown | 116 | 57.8% |
| Stagflation | 32 | **90.6%** |

### 4.3 前两名资产选择频率（全部有效组合）

| 窗口 | 选择频率（rank1+rank2 合计） |
|---|---|
| Rolling36 | XLK=141, SPY=127, XLU=45, GLD=27, XLE=19, IEF=15 |
| Rolling60 | SPY=220, XLK=186, XLU=76, XLE=45, GLD=37, IEF=30 |
| Expanding | XLK=295, IEF=282, XLU=187, GLD=174, XLE=169, SPY=141 |

**观察**：Rolling36/60 偏好 **XLK、SPY**（成长/股票）；Expanding 明显转向 **IEF、GLD**（防御/避险），
并大幅降低 SPY。说明窗口长度会显著改变"同类 Regime 内"的最优资产选择。

### 4.4 平均前两名 Sharpe

| 窗口 | rank1 均值 | rank2 均值 | 有效月 |
|---|---|---|---|
| Rolling36 | 1.633 | 1.330 | 187 |
| Rolling60 | 1.448 | 1.144 | 297 |
| Expanding | 1.136 | 0.818 | 624 |

---

## 5. 主模型建议（待确认）

**推荐：Rolling 60 作为主模型资产表现估计窗口**，理由：

1. **样本覆盖更好**：Rolling60 在 Slowdown 全覆盖、Expansion 有 86/156 有效月，
   优于 Rolling36（Overheating 全程 0 有效月）。
2. **前两名稳定性可接受**：Rolling36 vs Rolling60 一致率 62.6%，Stagflation 90.6%，
   优于任一 Rolling 与 Expanding 的对比（31%–35%）。
3. **避免过拟合短窗口**：Rolling36 的 Sharpe 偏高但样本少，可能高估；
   Rolling60 在样本与信号时效间折中。
4. **Expanding 不作为主选**：虽然全覆盖，但前两名资产与 Rolling 窗口仅约 1/3 一致，
   且平均 Sharpe 最低，说明长期混合会稀释"同类 Regime"信号。

**配套规则（不改阈值、不填充）**：
- 固定阈值保留（0.025075 / 0.027540），**不因样本不足而修改**。
- 样本不足的 Regime（<12 月）保留 `insufficient=True`，**不填充 Sharpe**；
  建议在 Task 4 回测中跳过该 Regime，或由项目组决定是否延长窗口 / 调整阈值规则。
- **不以最高历史 Sharpe 作为唯一选择标准**：应同时参考前两名稳定性、样本充足性。

**需要项目组确认**：
1. 是否采纳 Rolling 60 为正式 `EST_WINDOW`？
2. 样本不足的 Regime 如何处理（跳过 / 用下一优 Regime / 延长窗口）？
3. 是否接受 Expanding 的低稳定性作为代价换取全覆盖？

---

## 6. 交付物清单

| 文件 | 内容 |
|---|---|
| `EstWindow_RegimeSamples.csv` | 每决策月×窗口×Regime 样本数、不足标记、阈值 |
| `EstWindow_Sharpe.csv` | 每决策月×窗口×Regime×资产 Sharpe |
| `EstWindow_Top2.csv` | 每决策月×窗口×Regime 前两名资产及 Sharpe |
| `EstWindow_Comparison.md` | 本比较报告 |

## 7. 范围说明

- **仅分析方案 A**（未提前开展方案 B）。
- **未修改正式参数**（`EST_WINDOW=36`、固定阈值均为原值，仅在本脚本内用 60 / Expanding 做对比测试）。
- **未运行 Task 4 回测**。
- **未修改原始 Excel**。
