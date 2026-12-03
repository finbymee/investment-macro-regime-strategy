# PIT 数据审计报告（Investment Project）

生成时间：2026-11-12
项目根目录：`D:\虚拟C盘\投资project`

---

## 1. 项目要求核对

原始文件：`D:\虚拟C盘\投资project\Investments_Group_Project.docx`（已读取原文，未覆盖）。

| 项目 | 原文要求 | 数据集 Guide | 是否一致 |
|---|---|---|---|
| Task 1 | Equal-weight + Markowitz 两个基准组合 | 未规定 | — |
| Task 2 | 高/低增长 × 高/低通胀 → 四 Regime | 信号列 L/M 固定滞后 2 个月 | 部分一致 |
| Task 3 | 各 Regime 下每资产历史均值/波动/Sharpe，选 Sharpe 最高两资产各 50% | 未规定 | — |
| Task 4 | 比较三策略：Equal-weight / Markowitz / Regime | 回测建议 2013–2025 | 一致 |
| Task 5 | 估计窗口长度或剔除 COVID 的稳健性检查 | 未规定 | — |
| 决策区间 | 未指定 | 2005–2012 校准，2013–2025 回测 | 以 Guide 为准 |
| Regime 阈值 | 未指定 | “未选择，需先商定过去-only 规则” | 本报告未定 |

**结论**：Brief 未指定样本年份、决策日与阈值规则；Guide 明确了 2005–2012 校准 / 2013–2025 回测，且阈值需用“过去-only”规则确定。本阶段不决定最终阈值，仅做测试用途敏感性检查。

---

## 2. 数据来源与口径

### 2.1 主数据源：ALFRED（免密 `alfredgraph.csv` 端点）

- 端点：`https://alfred.stlouisfed.org/graph/alfredgraph.csv`
- 参数：`id`（系列）、`cosd`/`coed`（观察期）、`vintage_date`（该日可见的数据库版本）
- 语义：`vintage_date=D` 返回在 D 日数据库中可见的该序列版本。等价 FRED API 的 `realtime_start/realtime_end`。
- 官方精确 `release_date`：**ALFRED 端点不提供**。本系统不伪造，改为记录 `first_seen_vintage_date`（该观察月首次出现的快照日期，作为上界）与 `release_date_status` 说明。

### 2.2 两个宏观序列（均为季节调整、月度）

| series_id | 名称 | 单位 | 频率 | 季节调整 | 来源 |
|---|---|---|---|---|---|
| `INDPRO` | Industrial Production: Total Index | 指数（基期随 vintage 变化，最新 2017=100） | 月度 | Seasonally adjusted | FRB G.17 / ALFRED |
| `CPIAUCSL` | CPI All Urban Consumers All Items | 指数 1982-1984=100 | 月度 | **Seasonally adjusted** | BLS / ALFRED |

### 2.3 CPI 口径核对（本阶段重点）

- 原 Excel `Macro Inputs` 使用的 CPI 列与 ALFRED `CPIAUCSL` **完全一致**（逐月核对差值 < 1e-10）。原 Excel 是 **Seasonally Adjusted**，不是 NSA。
- 之前误将 CPIAUCSL 标为 NSA，本次已修正为 Seasonally adjusted。
- `CPIAUCNS`（Not seasonally adjusted）已单独下载作为对照，**不混入主数据**。
- 费城联储 CPI 标为 seasonally adjusted，但为**季度 vintage**（季中点），粒度不足以做月频首发布判断，仅用于水平交叉验证。

### 2.4 交叉验证数据源：Philadelphia Fed Real-Time Data Set

| 文件 | 变量 | 频率 | 覆盖 | 用途 |
|---|---|---|---|---|
| `ipt_iptMvMd.xlsx` | Industrial Production Index (IPT) | 月度 vintage 矩阵 | 1962:11–2026:10 | 与 ALFRED INDPRO 水平核对 |
| `cpi_cpiQvMd.xlsx` | CPI（SA） | 季度 vintage 矩阵 | 1965:Q4–2026:Q3 | 仅水平交叉验证，不做月频时点 |
| `ipt_ipt_first_second_third.xlsx` | IPT 第一/二/三次发布值 | 月度 | 完整 | 补充首发布 |

**交叉验证结果**：最新水平逐月匹配（INDPRO 最大差 0.05，源于四舍五入；CPI 差 0）。首发布水平差较大，原因是 Philadelphia 月度 vintage 日期（月中）与 ALFRED 月末快照日期不同，且跨年含基期重定与 SA 修订，**不能视为不一致，只标记为不同日期版本**。

---

## 3. 历史覆盖与存储

### 3.1 快照（Vintage）覆盖

| 序列 | vintage 数量 | 快照日期范围 | 说明 |
|---|---|---|---|
| INDPRO | 338 | 2004-01-31 至 2026-11-12 | 2004–2026 每月月末 + 边界 20 日样本 + 当日 |
| CPIAUCSL | 338 | 2004-01-31 至 2026-11-12 | 同上 |

- 存储总行数：93,338（含所有版本与官方空值行）。
- 每个 2005–2025 观察月最多保留 **310 个版本**（INDPRO）/ **309 个版本**（CPI），最少 21 个版本。
- 无重复主键（series, obs_date, vintage_date）＝0。

### 3.2 观察值覆盖

| 序列 | 观察值范围 | 2005-01 至 2025-12 覆盖 |
|---|---|---|
| INDPRO | 1921-01 至 2026-09 | 252 个月齐全（含缺失处理） |
| CPIAUCSL | 1947-01 至 2026-10 | 252 个月，其中 2025-10 官方缺失 |

### 3.3 决策日快照

- `PIT_Monthly_Snapshots/`：**156 个文件**，覆盖 **2013-01-31 至 2025-12-31** 每个月末，每个文件含 INDPRO + CPIAUCSL 两条记录。
- 汇总文件 `PIT_Monthly_Snapshots.csv`：312 行，所有 `yoy` 非空（status=ok）。
- 每个快照记录 `asof`（决策日）、实际使用 `obs_date`、`vintage_date`、`yoy`、`first_seen_vintage_date`、`status`。

---

## 4. PIT 查询与 YoY 逻辑

### 4.1 信息集定义

`PITStore.get(series, asof)` 只返回 `vintage_date <= asof` 的记录；同一 obs_date 取该时点最新版本；官方空值**不向前/向后填补**；返回完整元数据。

### 4.2 YoY 计算

`PITStore.get_yoy(series, asof)`：

1. 取 `<= asof` 的最近一个完整 ALFRED vintage（**单一 vintage，不拼接**）。
2. 若最新观察月值或 12 个月前基期值缺失，自动退回到最近一个两者均可用的观察月。
3. 在**同一 vintage 内**用 `value / value(t-12) - 1` 计算，不采用行位移 `pct_change(12)`。

### 4.3 2025 政府停摆（已核验）

| 观察月 | 现象 | 处理 |
|---|---|---|
| CPIAUCSL 2025-10 | BLS 官方未发布（永久缺失） | **不插值**，保留 NaN；回退到 2025-09 |
| INDPRO 2025-09 | 首发布延迟至 2025-12-20 | 按实际可见日期 |
| INDPRO 2025-10/11/12 | 2026-01 批量补发 | 按实际可见日期 |

As-of 测试已验证：2025-11-30 时 CPI 退到 2025-09（因 10 月永久缺失），INDPRO 退到 2025-08；2025-12-31 时 INDPRO 到 2025-11，CPI 到 2025-11；2026-01-31 时 INDPRO 到 2025-12。

---

## 5. 修订统计（YoY，单位百分点 pp）

### 5.1 INDPRO（修订显著）

| 区间 | First-Original MAR | 最大 | AsOf-Original MAR | 最大 | Latest-First MAR | 最大 |
|---|---|---|---|---|---|---|
| 2005–2025 | 1.137 | 3.671 | 1.097 | 3.210 | 1.137 | 3.671 |
| 2013–2025 | 1.192 | 3.515 | 1.127 | 3.210 | 1.192 | 3.515 |

**含义**：INDPRO 首发布 YoY 与最终值平均相差约 1.1–1.2pp，最大 3.7pp。用最终值（原 Excel）回测会系统性扭曲增长信号。

### 5.2 CPIAUCSL（几乎不修订）

| 区间 | First-Original MAR | 最大 | Latest-First MAR | 最大 |
|---|---|---|---|---|
| 2005–2025 | 0.033 | 0.150 | 0.033 | 0.150 |
| 2013–2025 | 0.026 | 0.126 | 0.026 | 0.126 |

**含义**：CPI 修订极小（因季节调整因子年度微调），回测中 CPI 风险较低，重点是 INDPRO。

### 5.3 结论

- 原 Excel = 最新/最终修订值（与 ALFRED 当前 vintage 逐月一致，差值浮点级）。
- First Release 与 Latest 的差异在 INDPRO 上不可忽略，**必须用 PIT 时点数据**。

---

## 6. Regime 分类敏感性（测试用途，非最终阈值）

为检验修订对 High/Low 与四 Regime 分类的影响，使用**临时阈值**＝原 Excel 2005–2012 中位数（INDPRO=0.0242，CPI=0.0266），2013 前固定，仅用于测试。

| 对比 | INDPRO High/Low 翻转 | CPI High/Low 翻转 | 四 Regime 翻转 |
|---|---|---|---|
| Original vs FirstRelease | 21 / 156 | 2 / 155 | 23 / 155 |
| Original vs HistoricalAsOf | 19 / 155 | 2 / 155 | 21 / 154 |
| Original vs Latest | 0 / 156 | 0 / 155 | 0 / 155 |

**结论**：仅因修订（首发布→最终）就导致 **约 13%–15% 的回测月份 Regime 标签变化**（23/155≈14.8%）。这证明使用最终值回测的 Regime 识别存在明显未来信息泄露。**本报告不决定最终阈值，仅标记为 TEST_ONLY。**

---

## 7. Task 2–3 数据适用性判断

### Task 2（Regime 识别）
- ✅ 可在每个历史决策日恢复当时 Growth 与 Inflation（PIT get_yoy，自动回退最新已公布月份）。
- ✅ 正确处理发布延迟与永久缺失（2025 停摆验证通过）。
- ✅ 同一 vintage 内重算 YoY，不拼接不同版本。
- ✅ 可用校准期数据（过去-only）确定阈值，不使用未来信息。
- ⚠️ 需团队商定阈值规则（建议用截至决策日的 expanding/rolling 过去样本，而非固定 2005–2012，避免阈值本身用未来）。

### Task 3（Regime-based Allocation）
- ✅ 可在每个决策时点恢复历史 Regime 标签。
- ✅ 可计算各资产在历史同类 Regime 下的均值/波动/Sharpe。
- ✅ 避免经济状态标签受未来修订影响（用 PIT 快照）。
- ✅ 为每月资产选择提供正确信息集。
- ⚠️ 1M Treasury 与 ETF 的限制见下。

### 1M Treasury（DGS1MO / RIFLGFCM01_N.M）
- 来源：FRED `DGS1MO`（日度年化），原 Excel 为月度平均年化收益率。
- 发布：H.15 日度，次日更新；无重大历史修订，PIT 需求低。
- **审计时段网络不可用**（FRED/ALFRED 连续 ReadTimeout），本次未下载完整 PIT 版本；已记录为“无法核对”，**未伪造**。Task 3 若需严格 PIT 无风险利率，应补充下载或使用“上月末已知值”作为代理并在文档说明。
- 现有 Excel 用 `1M Treasury yield / 1200` 作月频无风险利率，符合常规。

### 六种 ETF（SPY/IEF/GLD/XLE/XLK/XLU）
- 来源：Yahoo Finance Adjusted Close，含分红/拆股追溯调整，价格四舍五入到美分。
- **限制**：Adjusted Close 是**追溯调整**的，无法从当前价库复原历史真实月收盘价；且分红/拆股调整会改变历史序列。
- 建议：若需严格时点，应以“未调整月收盘价 + 当月分红再投资”重建总收益；否则应视为近似总收益序列，并在报告注明。

---

## 8. 已知缺口与限制

1. ALFRED 不提供官方精确 `release_date`，本系统用 `first_seen_vintage_date`（快照上界）代替，已明确标注。
2. 2004-01-31 早期快照 ALFRED 返回更长历史（1921 起），2004-02 起因端点截断仅返回新增点；已保留为真实响应，未伪造中间月份。2004 年 1–11 月基期快照已补齐，2005 YoY 可计算。
3. 月末快照无法捕捉“同月内出现又撤销”的修订，只能捕捉月末可见版本；2025 边界有 20 日样本作为补充。
4. 1M Treasury 的 PIT 完整版本未下载（网络不可用）。
5. ETF Adjusted Close 为追溯调整价，非严格时点价。
6. 费城联储 CPI 为季度 vintage，不能用于月频时点判断，仅作水平交叉验证。

---

## 9. 结论

已建立覆盖 2005–2025 完整观察期、2013–2025 每月决策日、每个观察月保留全部月度版本（每 obs 最多 310 版）的 PIT 数据系统，并通过 14 项自动化测试。系统能从任意历史决策日恢复真实可得宏观信息，正确处理修订、发布延迟与永久缺失，不插值、不伪造、不拼接不同 vintage。

**核心发现**：INDPRO YoY 修订平均约 1.1–1.2pp（最大 3.7pp），导致约 15% 回测月份 Regime 标签变化；CPI 修订可忽略。原 Excel 为最终值，直接用于回测会引入显著未来信息泄露。因此后续 Task 2–3 应使用 `PIT_Monthly_Snapshots/` 提供的 PIT 时点数据。
