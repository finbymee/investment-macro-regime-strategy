# 方案 A 正式参数与分析汇总（Rolling 60 Months）

生成时间：2026-11-15
项目根目录：`D:\虚拟C盘\投资project`

## 1. 正式参数（用户已确认）

| 参数 | 值 |
|---|---|
| Calibration Window | 96 个月（2005-01 ~ 2012-12） |
| Growth Threshold | 0.025075（校准期中位数，保留） |
| Inflation Threshold | 0.027540（校准期中位数，保留） |
| EST_WINDOW | **60**（Rolling 60 Months） |
| MIN_REGIME_SAMPLES | 12（样本不足警戒，暂时保留） |
| Backtesting Period | 2013-01 ~ 2025-12（156 决策月） |

> 固定阈值不允许使用未来数据重算；本分析只用过去 60 个月已实现收益。

## 2. 数据与时间逻辑

- PIT INDPRO / CPI：固定阈值由 2005-2012 校准期中位数确定（过去-only）。
- 决策日 m 月初 → 使用截至 m-1 月的已实现资产收益（窗口：m-60 至 m-1）。
- 无风险利率：已审核的原 Excel 数据（`Monthly_Risk_Free_Rate.csv`），
  `Rf = yld/1200`，遵守可得性（决策日 m 用 m-1 月均值）。
- 每月用过去 60 个月历史资产收益计算各 Regime 下的 Sharpe，选择当前 Regime 下
  Sharpe 最高的两种资产各 50%，用于下一期（m 月）投资。
- 时间顺序已验证：`win_end == decision - 1月`，156 决策月全部符合。

## 3. 各 Regime 样本数量（156 决策月）

| Regime | 平均样本数 | 最小 | 最大 | 不足月数（<12） |
|---|---|---|---|---|
| Expansion | 13.5 | 0 | 31 | 70/156 |
| Overheating | 6.4 | 0 | 13 | 140/156 |
| Slowdown | 31.9 | 15 | 46 | 0/156 |
| Stagflation | 8.2 | 0 | 34 | 117/156 |

### 样本不足月份区间

- **Expansion**：2020-03-01~2025-12-01
- **Overheating**：2013-01-01~2022-05-01; 2023-10-01~2025-12-01
- **Slowdown**：无不足
- **Stagflation**：2013-07-01~2023-03-01

> 样本不足时**不修改阈值、不伪造数据**，保留 `insufficient=True`，暂不生成正式资产排名。

## 4. 六种资产 Sharpe 与资产排名

完整逐月明细见 `PlanA_Rolling60_Sharpe.csv`。样本足够时各 Regime 前两名资产选择频率：

| Regime | 有效月 | 前两名资产频率（rank1+rank2） |
|---|---|---|
| Expansion | 86 | {'SPY': 60, 'XLK': 52, 'IEF': 20, 'XLU': 15, 'XLE': 14, 'GLD': 11} |
| Overheating | 16 | {'XLE': 16, 'XLU': 16} |
| Slowdown | 156 | {'SPY': 149, 'XLK': 111, 'XLU': 45, 'IEF': 4, 'GLD': 3} |
| Stagflation | 39 | {'XLK': 23, 'GLD': 23, 'XLE': 15, 'SPY': 11, 'IEF': 6} |

- 正式前两名仅在样本 >= 12 时给出（297/624 组合有效）。
- 样本不足组合共 327 个（占 52.4%），其中：
  - Overheating 在 140/156 决策月样本不足，**几乎全程无法生成正式排名**。

## 5. fallback 备用规则研究（仅供比较，未实施）

建议备用规则：样本不足的 Regime 用**过去 60 个月全部 Regime 的无条件 Sharpe 前两名**作为 fallback。

- fallback 前两名资产频率（156 决策月）：{'XLK': 132, 'SPY': 122, 'XLU': 24, 'IEF': 15, 'GLD': 14, 'XLE': 5}
- fallback 全部 156 决策月都能提供前两名。
- **与正式前两名（样本足够时）对比**：完全一致率仅 **30.8%**（rank1 47.7% / rank2 33.8%）。
  - 说明无条件混合 Sharpe 与"条件于当前 Regime"的选择差异较大；
  - fallback 偏向 XLK / SPY（成长/股票），而 Regime 条件选择会随宏观状态切换。

**结论（待确认）**：fallback 可作为**应急兜底**（保证每月都有持仓），
但它与正式 Regime 条件选择的一致率仅约 1/3，会**显著改变投资风格**。
是否采用 fallback、或样本不足时如何处理（跳过该月 / 持现金 / 用最近可用 Regime），需项目组决定。

## 6. 交付物清单

| 文件 | 内容 |
|---|---|
| `PlanA_Rolling60_Samples.csv` | 每决策月×Regime 样本数、insufficient 标记 |
| `PlanA_Rolling60_Sharpe.csv` | 每决策月×Regime×资产 Sharpe |
| `PlanA_Rolling60_Top2.csv` | 每决策月×Regime 前两名（正式，样本足够时） |
| `PlanA_Fallback_Top2.csv` | 每决策月 无条件 Sharpe 前两名（备用规则） |
| `PlanA_Fallback_Comparison.csv` | fallback vs 正式对比 |
| `PlanA_Rolling60_Summary.md` | 本汇总报告 |

## 7. 范围说明

- **未开展方案 B**、**未运行 Task 4 回测**、**未修改正式参数**。
- **未修改原始 Excel**；所有新文件在 `D:\虚拟C盘\投资project`。

## 8. 需项目组决定的事项

1. 样本不足的 Regime（尤其 Overheating 几乎全程）如何处理：
   a) 跳过该月 / 该 Regime；b) 用 fallback（无条件前两名）；c) 持现金 / 无风险资产。
2. 是否接受 fallback 与正式选择仅 30.8% 一致、会改变投资风格这一代价。
3. MIN_REGIME_SAMPLES=12 是否保留，或按 Overheating 的实际可得样本调整（**不推荐下调**，需谨慎）。
