# 方案 A 数据 QA 报告（Scheme A Data QA Report）

生成时间：2026-11-15
项目根目录：`D:\虚拟C盘\投资project`

## 1. 信号来源验证（核心发现）

### 1.1 原 Excel 信号是 Latest Vintage，不是 PIT As-of

用 PIT as-of 重新计算决策月 `m` 的信号（obs = m-2 宏观 YoY，as-of = m-1 月末），
与原 Excel `gsig`/`csig` 逐月对比：

| 指标 | INDPRO（gsig） | CPIAUCSL（csig） |
|---|---|---|
| 对比月数 | 250 | 251 |
| 平均绝对差 | **0.0114** | 0.0003 |
| 最大绝对差 | **0.0367** | 0.0015 |
| 差异显著（>0.005） | 大量月份 | 很少 |

**结论**：原 Excel 的 `gsig` 差异显著（INDPRO 最大差 3.7 个百分点），
说明它用的是 **Latest Vintage（最终修订值）**，而非决策时的 PIT as-of 值。
CPI 修订较小（0.03 个百分点），但 INDPRO 修订对增长信号影响很大。

> **仅靠 t-2 滞后不足以规避历史修订问题**。原 Excel 的 t-2 信号虽规避了发布滞后，
> 但未规避**数据修订**（vintage 差异）。必须改用 PIT as-of 信号。

### 1.2 修正后信号对 Regime 分类的影响

用固定阈值（Growth 0.025075 / Inflation 0.027540）对 PIT as-of 信号分类，
与原 Excel 信号分类对比：

| 区间 | Regime 分类不同月数 |
|---|---|
| 全样本（2005-2025） | 47 / 250（18.8%） |
| 回测期（2013-2025） | **22 / 154（14.3%）** |

回测期差异月份（PIT vs 原 Excel）：2013-01、2013-10、2013-12、2014-01~04、2015-04、
2017-12、2018-02、2018-07、2019-03~05、2022-02~03、2022-07~12。

**主要模式**：原 Excel（Latest）把很多月份判为 `Slowdown`，PIT as-of（修订前的增长初值）
判为 `Expansion`——因为 INDPRO 初值常被上修，Latest 值偏高，导致原 Excel 增长信号偏高，
反而不易落入高增长 Regime。

> 这是**实质性差异**：修订前的增长信号（PIT）比最终修订值更低，
> 因此用 PIT as-of 后，更多月份被正确判定为高增长（Expansion/Overheating）。

### 1.3 PIT 信号可得性

| 序列 | PIT as-of 信号缺失月数（回测期） | 缺失月份 |
|---|---|---|
| INDPRO | 2 | 2025-11、2025-12 |
| CPIAUCSL | 1 | 2025-12 |

- 2025-11：需 obs=2025-09 INDPRO，但该 obs 首次 vintage 为 2025-12-20（> 决策 as-of 2025-10-31），
  **真实时点尚不可得**（正确 PIT 行为）。
- 2025-12：需 obs=2025-10 INDPRO，同样 as-of 2025-11-30 前无版本。
- 这些月份信号缺失 → 当前 Regime 无法判定 → 按"样本不足"处理为 100% 无风险（符合规则）。

## 2. 无风险利率 QA

- 来源：原 Excel 已审核数据（`Monthly_Risk_Free_Rate.csv`），`Rf = yld/1200`。
- 覆盖 2005-2025 共 252 月，无缺失、无重复，与原 Excel 逐月一致（max diff < 1e-12）。
- 可得性：决策月 `m` 取 `m-1` 月均值（DGS1MO 月均须待月结束后完整）。
- 与 db.nomics `FED/H15/RIFLGFCM01_N.M` 交叉验证 max abs diff = 0.0（252 月全对）。

## 3. 资产收益 QA

- 六种 ETF（SPY/IEF/GLD/XLE/XLK/XLU）月度收益率，2005-01~2025-12 无缺失。
- 持有期收益 = 决策月 `m` 的资产收益（决策 m 月初配置，持有 m 月）。
- 时间顺序已验证：`next_month == decision`（156 决策月全对）。

## 4. 时间顺序与未来数据检查

- 决策月 `m`：信号（m-2 宏观 YoY）as-of m-1 月末，收益窗口 m-60~m-1，无风险 m-1 月。
- 全部使用决策时点已可得数据，**无未来数据泄露**。
- 固定阈值由 2005-2012 校准期确定（过去-only）。

## 5. 结论与修正动作

1. **原 Excel 的 gsig/csig 不是 PIT as-of**，必须修正为 PIT as-of 信号。
2. 本方案已采用 PIT as-of 信号重算（`Scheme_A_Final_Sharpe.csv` / `Scheme_A_Monthly_Allocation.csv`）。
3. 修正后 Regime 分类 14.3%（回测期）发生变化，主要表现：更多月份判为高增长 Regime。
4. PIT 信号缺失月份（2025-11/12）按样本不足处理为 100% 无风险，正确。

## 6. 交付物

| 文件 | 内容 |
|---|---|
| `data/PIT/PIT_Signal_QA.csv` | PIT vs 原 Excel 信号逐月对比 |
| `Scheme_A_Final_Sharpe.csv` | 修正信号下的 Sharpe（正式/原始值） |
| `Scheme_A_Monthly_Allocation.csv` | 修正信号下的月度配置 |
