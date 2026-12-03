# DATA DICTIONARY — PIT 数据系统字段定义

所有日期字段均为 `YYYY-MM-DD`；值为 `NaN` 表示官方缺失（不插值）。

## PIT 存储（`data/PIT/pit_store.parquet`）

| 字段 | 类型 | 定义 | 单位 | 来源 / 说明 |
|---|---|---|---|---|
| `series_id` | str | 序列标识 | — | `INDPRO` / `CPIAUCSL` |
| `obs_date` | date | 数据对应的观察月份（月初） | — | ALFRED observation_date |
| `vintage_date` | date | 该数据版本的可见日期（快照日） | — | ALFRED vintage_date |
| `value` | float | 该版本指数值 | 指数点 | 基期随 vintage 变化（INDPRO 最新 2017=100） |
| `source` | str | 数据来源 | — | `ALFRED/Federal Reserve Board G.17` 或 `ALFRED/U.S. Bureau of Labor Statistics` |
| `frequency` | str | 数据频率 | — | `monthly` |
| `units` | str | 数据单位 | — | INDPRO: `Index; base period varies by vintage (2017=100 latest)`；CPI: `Index 1982-1984=100` |
| `seasonal_adjustment` | str | 季节调整口径 | — | `Seasonally adjusted`（两者均为 SA） |
| `release_date` | date | 官方首次发布日期 | — | **空值**：ALFRED 端点不提供；未伪造 |
| `first_seen_vintage_date` | date | 该 obs 首次出现的快照日期（上界） | — | 用于近似首发布时点 |
| `release_date_status` | str | 发布日期可得性说明 | — | `not_available_from_alfredgraph; see first_seen_vintage_date` |
| `value_status` | str | 值状态 | — | `available` / `missing_in_source` |
| `ingested_at` | datetime | 入库时间 | — | 追踪用 |
| `cache_origin` | str | 缓存来源 | — | `alfred_raw_cache` / `phase1_legacy_pit` / `phase1_alfred_sample` |

## PIT 查询返回值（`PITStore.get` / `get_yoy`）

| 字段 | 定义 |
|---|---|
| `asof` | 查询的决策时点 |
| `obs_date` | 实际使用的观察月（可能因最新未公布而回退） |
| `value` | 该 obs 在 asof 可见的最新指数值 |
| `base_obs_date` | 12 个月前基期观察月 |
| `base_value` | 基期值（同一 vintage 内） |
| `yoy` | 同比变化率 = value / base_value - 1（小数） |
| `vintage_date` | 实际使用的完整 vintage 日期 |
| `base_vintage_date` | 基期版本日期（与 vintage_date 相同，保证同 vintage） |
| `first_seen_vintage_date` | obs 首次出现快照日期 |
| `actual_available_date` | 实际可见日期（= first_seen_vintage_date 上界） |
| `status` | `ok` / `no_vintage_available` / `missing_observation_or_base` / `no_observation_with_valid_yoy` |

## 修订对比（`data/PIT/PIT_Revision_Comparison.csv`）

| 字段 | 定义 |
|---|---|
| `series_id` | 序列标识 |
| `obs_month` | 观察月 |
| `comparison_decision_date` | 该 obs 用于 As-of 比较的示例决策日（obs+2 个月月末） |
| `original_excel_index` | 原 Excel 指数值（= 最终修订值） |
| `original_excel_yoy` | 原 Excel YoY（小数） |
| `first_seen_vintage_date` | 首发布快照日期 |
| `first_release_index` / `first_release_yoy` | 首发布版本指数 / YoY（同 vintage） |
| `historical_asof_vintage` / `historical_asof_index` / `historical_asof_yoy` | 示例 As-of 决策日可见版本 |
| `latest_vintage_date` / `latest_index` / `latest_yoy` | 2026-11-12 最新版本 |
| `first_minus_original_pp` 等 | 修订差（单位：百分点 pp，即小数×100） |
| `release_date` | 空值（ALFRED 不提供） |
| `release_date_note` | 说明 |

## 决策日快照（`PIT_Monthly_Snapshots/`）

每个文件含 INDPRO、CPIAUCSL 两行，字段同 `get_yoy` 返回值，另加 `decision_rule`（月末；自动选最新已发布且有同 vintage YoY 的观察月）。

## 其他

- 修订统计（`Revision_Stats` sheet）：`mean_revision_pp`（有符号均值）、`mean_absolute_revision_pp`（MAR）、`max_absolute_revision_pp`、分布分位数 p05/p25/p50/p75/p95。
- 分类敏感性（`Classification_Test` sheet）：**TEST ONLY**，阈值固定为原 Excel 2005–2012 中位数，非最终 Regime 规则。
- ETF 资产列：`SPY`(美国股票)、`IEF`(美国国债)、`GLD`(黄金)、`XLE`(能源)、`XLK`(科技)、`XLU`(公用事业)。
- 无风险利率：`1M Treasury annual yield (%) / 1200` → 月频无风险收益率（小数）。
- ETF 收益率：`AdjClose(t)/AdjClose(t-1)-1`（追溯调整价，近似总收益）。
