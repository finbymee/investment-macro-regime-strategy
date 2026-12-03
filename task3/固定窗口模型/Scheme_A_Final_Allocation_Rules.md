# 方案 A 最终分配规则（Scheme A Final Allocation Rules）

生成时间：2026-11-15
项目根目录：`D:\虚拟C盘\投资project`

## 1. 正式参数（用户确认，不得修改）

| 参数 | 值 |
|---|---|
| Calibration Window | 96 个月（2005-01 ~ 2012-12） |
| Growth Threshold | 0.025075（校准期中位数） |
| Inflation Threshold | 0.027540（校准期中位数） |
| EST_WINDOW | 60 个月（Rolling 60 Months） |
| MIN_REGIME_SAMPLES | 12 个月（样本不足警戒） |
| Backtesting Period | 2013-01 ~ 2025-12（156 决策月） |

## 2. 信号来源（关键修正）

**原 Excel 的 `gsig` / `csig` 为 Latest Vintage（最终修订值），不是 PIT As-of**。
经 QA（见 `Scheme_A_Data_QA_Report.md`）确认，INDPRO 修订显著（PIT vs Latest 平均差 0.011、
最大 0.035），仅靠 t-2 滞后不足以规避历史修订。**本方案改用 PIT As-of 信号**：

- 决策月 `m`：信号 = 宏观观察月 `m-2` 的同比 YoY，取 `as-of = m-1 月末` 的 ALFRED vintage。
- 即：决策时只使用当时已发布（<= m-1 月末）的 m-2 月宏观数据，避免未来信息。

**固定阈值不因样本不足而修改**，仍为 2005-2012 校准期中位数。

## 3. 资产表现估计

- 决策月 `m`，用过去 60 个月（`m-60` 至 `m-1`）已实现资产收益。
- 无风险利率：`Monthly_Risk_Free_Rate.csv`，`Rf = yld/1200`，决策月 `m` 取 `m-1` 月均值（可得性限制）。
- Sharpe：`Annualized Sharpe = sqrt(12) × Mean(Excess)/Std(Excess)`，样本标准差 ddof=1。
- 只使用截至决策日已实现的收益，无未来数据。

## 4. 样本不足处理（主模型规则）

当决策月 `m` 的**当前 Regime** 在过去 60 个月中的样本数 `< 12` 时：

1. **不使用**该 Regime 的不可靠 Sharpe 排名；
2. **不使用** Unconditional Sharpe Fallback 作为主模型规则；
3. **当月 100% 配置到无风险资产**，使用已确定的月度 Risk-free Rate；
4. **保留**该月份投资组合收益（= 无风险利率），不从回测中删除。

Unconditional Sharpe Fallback 仅作**备用对照**，后续可在 Task 4 中单独比较。

## 5. 正常配置（样本充足）

当前 Regime 样本 ≥ 12 时：
- 计算该 Regime 下六种资产的历史 Sharpe；
- 选 Sharpe 最高的**两种资产，各配置 50%**；
- 用于**下一期（决策月 m 对应的持有月 m）**投资。

## 6. 时间口径（统一）

| 阶段 | 定义 |
|---|---|
| 决策日 | 每月初 `m`（回测期 2013-01 ~ 2025-12） |
| 历史估计期 | `m-60` 至 `m-1` 月（已实现收益） |
| 信号 | `m-2` 月宏观 YoY（as-of `m-1` 月末） |
| 无风险利率 | `m-1` 月均值（可得性限制） |
| 持有期 | `m` 月（决策后下一期） |
| 收益实现 | 持有月 `m` 的资产/无风险收益 |

> `Scheme_A_Monthly_Allocation.csv` 中 `next_month` 恒等于 `decision`（持有月 = 决策月），
> `next_ret` 为持有月实际收益（正常 = 0.5×asset1+0.5×asset2，不足 = 无风险利率）。

## 7. 结果概要

- 156 个决策月：**125 正常配置 + 31 个样本不足月（100% 无风险）**。
- 样本不足月按 Regime：Stagflation 13、Overheating 12、Slowdown 4（Expansion 无不足月）。
- 正常配置资产偏好：
  - **Expansion**：SPY、XLK（成长股）
  - **Overheating**：XLE、XLU（能源、公用事业）
  - **Slowdown**：SPY、XLK、XLU
  - **Stagflation**：XLK、SPY、GLD
- 全部月平均持有收益 1.02%（正常月 1.22%、无风险月 0.20%）。

## 8. 交付物

| 文件 | 内容 |
|---|---|
| `Scheme_A_Final_Sharpe.csv` | 每决策月×Regime×资产 Sharpe（formal_sharpe 正式值 / raw_sharpe 原始值） |
| `Scheme_A_Monthly_Allocation.csv` | 每决策月配置（Regime、样本数、insufficient、两资产、权重、是否无风险、下一期收益） |
| `Scheme_A_Final_Allocation_Rules.md` | 本分配规则 |
| `Scheme_A_Data_QA_Report.md` | 数据 QA 报告（含 PIT 信号验证） |

## 9. 范围说明

- **未运行最终 Task 4 回测**（仅生成逐月配置与收益，未计算组合净值/绩效）。
- **未修改原始 Excel**、未修改正式参数。
- **未开展方案 B**；Unconditional Fallback 仅作备用对照。
