# Risk Free Rate Audit — 月度无风险利率

生成时间：2026-11-15
项目根目录：`D:\虚拟C盘\投资project`

## 1. 数据来源核对

| 项目 | 结果 |
|---|---|
| FRED Series ID | **DGS1MO**（1-Month Treasury Constant Maturity Rate） |
| 对应 db.nomics | `FED/H15/RIFLGFCM01_N.M`（原 Excel Source 标注） |
| 定义 | Monthly – U.S. government securities/Treasury constant maturities/Nominal – 1-month |
| 频率 | 月度（db.nomics 序列本身为月度均值） |
| 单位 | 年化收益率，百分比（%） |
| 日度来源 | DGS1MO 为日度收益率，月度值为该月内日度收益率均值 |

**结论**：原 Excel 中 `1M Treasury Yield` 列对应的 FRED Series ID 确为 **DGS1MO**；
数据为日度年化收益率的**月度平均值**，单位为**百分比**，与原 Excel 完全一致。

## 2. 覆盖与质量检查

| 检查项 | 结果 |
|---|---|
| 覆盖范围 | 2005-01 至 2025-12，共 **252** 个月 |
| 缺失值 | **0**（`yld` 无缺失） |
| 重复月份 | **0** |
| 数值范围 | 0.00% – 5.57% |
| 异常值 | 无（全部为正且 < 100%，符合 1M 短期利率特征） |
| 与 Excel 自带 RF 列核对 | `rf == yld/1200`，最大绝对差 < 1e-12 |

**说明**：无风险利率列无缺失。宏观信号（CPI）在 2025-10 官方缺失，
导致 `Inflation signal (t-2)` 在 2025-12 缺失（详见方法论文档），与无风险利率无关。

## 3. 月度无风险利率构建

转换公式：

    Rf_monthly = Annualized_Yield_Percent / 1200

字段说明（`Monthly_Risk_Free_Rate.csv`）：

| 字段 | 定义 |
|---|---|
| `Month` | 数据对应月份 |
| `annual_yield_pct` | 原始年化收益率（%） |
| `monthly_risk_free_rate` | 月度无风险收益率（小数）= annual_yield_pct / 1200 |
| `source` | 数据来源：FRED DGS1MO 月度均值 |
| `conversion_formula` | 使用的转换公式 |
| `note` | 说明 |

**重要说明**：这是**基于 1M Treasury Yield 的月度近似无风险收益率**，
而非精确的国债持有期总收益（T-bill 持有期总收益需考虑到期滚动与折价买入价，本近似用票面年化收益率简单折算）。

## 4. 时间可得性（as-of）

DGS1MO 为**日度**数据，通常在下一个工作日更新。某月月度均值须待该月**全部交易日结束后**才完整。

**可得性规则**：决策日 `asof`（某月末）时，当月月度均值尚未完整，
可得的最近完整月度均值为**前一个月**（m-1）。

    asof_available_rf_month(asof) = 前一个自然月的月度均值

示例 as-of 查询（`asof_query`）：

| 决策日 | 可用无风险利率所属月份 |
|---|---|
| 2013-01-31 | 2012-12 |
| 2020-04-30 | 2020-03 |
| 2025-12-31 | 2025-11 |

**限制记录**：原 Excel 只有**最终月度值**，无 DGS1MO 的 PIT vintage 版本；
无法恢复历史精确发布时间。本 as-of 规则采用**保守假设**（月结束后才完整可得），
**不会提前使用未公布数据**，但**不能声称这是真实时点 PIT**。此处不伪造任何发布时刻信息。

## 5. 与 Task 3 的衔接

- 同一份 `Monthly_Risk_Free_Rate.csv` 用于方案 A 与方案 B。
- 为满足"资产收益与无风险利率月份一致 + 决策日可得"，统一采用：
  **决策日 m 月末，资产收益与无风险利率均取 m-1 月**（m 月无风险利率不可得，故资产收益同步取 m-1 保持一致）。
- Regime 信号采用原 Excel 的 `Growth signal (t-2)` / `Inflation signal (t-2)`（已滞后 2 个月，决策日可得）。
