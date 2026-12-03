# Scheme A — Real PIT As-of + Actual Release Date 方法论报告

生成时间：2026-11-15

## 1. 为什么取消固定 t-2

原 Scheme A 使用 `obs_month = decision_month - 2`（固定 2 个月滞后），假设宏观数据在决策时点前 2 个月一定可得。

**问题**：固定 t-2 是人为规定，未基于每个指标的真实发布日期：
- 它假设 INDPRO 和 CPI 的发布规律一致、滞后一致——实际上两个指标的发布时点和频率可能不同。
- 它无法处理发布延迟（如 2025 年政府停摆期间 INDPRO/CPI 延迟发布）。
- 它未考虑"当月无新发布时应该沿用上次数据"的情况。

**修正**：取消固定 t-2，改为根据每个决策日 D 的实际数据可得性，动态确定各指标最新已发布的观察月份。

## 2. 为什么使用实际 Release Date

决策应基于"决策时点投资者真实能看到的信息"。固定 t-2 是人为滞后，而实际发布日期反映了真实的信息可得性。

### 决策时点定义
- 每月第一个交易日进行投资决策。
- 决策截止时间：**每月 1 日**（保守假设，无 intraday 发布时间信息，采用月初作为截止）。
- 由于无精确的官方发布时间（见下），采用保守规则：**只有 vintage_date <= 决策日期的数据才可用**。

### 官方 Release Date 与 ALFRED Vintage 的区别
- **Release Date**：数据实际公布的日期（BLS CPI 官方发布日期 / Fed G.17 INDPRO 发布日期）。
- **Vintage Date**：ALFRED 数据库中该数据版本从何时开始可见。

**重要**：本项目的 `pit_store.parquet` 中 **`release_date` 字段全部为 NULL**（ALFRED alfredgraph.csv 不提供官方发布日期）。因此：
- 无法获得精确官方 Release Date。
- 使用 **`first_seen_vintage_date` 作为保守的信息可得性上界**。
- 必须标记：**发布精度 = proxy（first_seen_vintage_date）**，非官方发布日期。
- 未伪造 Release Date。

### PIT As-of 如何防止未来信息泄露
每个决策日 D 的查询：
```python
vs = store.df[(store.df.series_id == sid) & (store.df.vintage_date <= D)]
```
只使用 `vintage_date <= D` 的版本。已验证 **vintage > decision_date 次数 = 0**（无未来信息泄露）。

## 3. 两个宏观指标的 Observation Month 为什么可能不同

INDPRO 和 CPIAUCSL 的发布节奏不同：
- **INDPRO**（Fed G.17）：通常在次月 15-17 日发布上月数据。
- **CPIAUCSL**（BLS）：通常在次月 10-13 日发布上月数据。

因此在同一个月末的 vintage 快照中，两个指标可获得的观察月份可能不同。本实现**分别独立确定**各指标最新可用 obs，不强制相同。

验证结果（2013-2025）：
- 多数月份两个指标 signal_age = 2m（一致）。
- **2025-11**：Growth age=3m（INDPRO 延迟）、Inflation age=2m（CPI 正常）——**不同**。
- **2025-12**：Growth age=4m、Inflation age=3m——**不同**（政府停摆延迟）。

## 4. 没有新数据发布时如何处理

规则：若决策日 D 时，某指标没有比上次更新的数据发布（即最新 obs 与上次相同），则**沿用上一次已公布的有效信号**（carry forward），不标记为缺失。

实现：`build_real_pit_signals()` 中，若 `real_pit_signal()` 返回的 obs 与上次相同，则复用上次的 YoY，并标记 `carry_forward=True`。

验证：2013-2025 中 Growth age>2 有 2 个月（2025-11/12），Inflation age>2 有 1 个月（2025-12），全部因政府停摆导致 carry forward，处理正确。

## 5. 如何计算 96 个月固定阈值

### 校准期
- 决策月：2005-01 ~ 2012-12（96 个月）。
- 每个月用其**自身决策日**（该月 1 号）的真实 PIT as-of 信号。
- 不使用单一 2012-12-31 快照、不使用固定 t-2、不使用 Latest Vintage。

### 阈值
```
Growth Threshold = Median(2005-01~2012-12 各决策月 Growth YoY)
Inflation Threshold = Median(2005-01~2012-12 各决策月 Inflation YoY)
```

### 结果
| 指标 | 阈值 | 有效样本 | 观察范围 |
|---|---:|---:|---|
| Growth | **0.030587** | 96/96 | 2004-11 ~ 2012-10 |
| Inflation | **0.027382** | 96/96 | 2004-11 ~ 2012-10 |

**96/96 有效**（无缺失）。因校准用逐月 as-of 而非单一快照，且已补充 2003 年数据（基期可得），故完整。

## 6. 如何处理历史 Vintage 修订

- 每个决策日 D 用 `vintage_date <= D` 的最新版本，即**当时可见的修订版本**。
- 不使用 2026 Latest Vintage。
- 不拼接不同 vintage（同一 vintage 内计算 YoY，分子分母同源）。
- 历史修订自然被"当时可得版本"捕获——这正是 PIT 的核心价值。

## 7. 为什么最低 Regime 样本数改成 8

原 MIN_REGIME_SAMPLES=12 过于严格，导致较多月份因样本不足被迫持有无风险资产（旧 t-2 + MIN=12 下有 30 个月）。

调整为 **MIN_REGIME_SAMPLES=8**：
- n >= 8：允许计算正式 Sharpe 并参与资产排名。
- n < 8：正式 Sharpe = NaN，不参与排名，当月 100% 配置无风险资产。
- n = 8~11：标记 `LOW_SAMPLE_WARNING=True`（估计稳定性提示），但仍按正式规则参与排名。

验证：MIN=8 下 17 个无风险月（Stagflation 9 + Overheating 8），MIN=12 下 25 个。差异 8 个月（n=8~11 区间），正是 LOW_SAMPLE_WARNING 区间。

## 8. 样本不足时为什么持有无风险资产

当当前 Regime 的历史样本不足（n < 8），该 Regime 的 Sharpe 估计不可靠（样本过少）。持有无风险资产是保守、无信息泄露的处理：
- 不填充不可靠的 Sharpe。
- 不使用 Unconditional Fallback 作主模型。
- 当月收益 = 无风险利率（已验证，误差 0）。

## 9. 2025 年政府停摆期间如何处理宏观数据

2025 年美国政府停摆导致：
- CPI 2025-10 官方缺失（未插值）。
- INDPRO 延迟发布。

处理：
- 决策日 2025-11/12 时，INDPRO 最新可得 obs = 2025-08（age=3m/4m），CPI = 2025-09（age=2m/3m）。
- 沿用最近一次已公布数据（carry forward），不伪造、不插值。
- 因两个指标都仍可判定，Regime 仍能完整判定（2025-11/12 为 Stagflation）。
- 不使用 2026 年 1 月后公布的数据回填。

## 10. 数据源审计结论

已彻底排除旧固定 t-2 路径：
- 无 `obs_month = decision_month - 2`（`build_real_pit_scheme_a.py` 用 `real_pit_signal()` 动态确定）。
- 无 `gsig = g_yoy.shift(2)` / `csig = c_yoy.shift(2)`。
- 未读取原 Excel `gsig/csig/g_yoy/c_yoy`（`load_etf_panel()` 只映射 Month+6 资产列）。

全部宏观数据可反向追溯：原始 PIT → 实际发布时间(proxy first_seen) → Decision As-of → YoY → Regime → Asset Selection（见 `Scheme_A_Real_PIT_Data_Lineage.xlsx`）。

## 11. 限制与不确定性

1. **Release Date 为代理**：官方发布日期不可得，用 `first_seen_vintage_date` 作为保守上界。这是本次最大的数据限制。
2. **决策时点**：采用每月 1 日（月初）作为保守决策截止，未细化到具体开盘时间（无 intraday 数据）。
3. **校准观测 96/96**：因补充了 2003 年基期数据，全部有效。
