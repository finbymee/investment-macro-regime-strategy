# Scheme A — Real PIT As-of 数据审计报告

生成时间：2026-11-15

## 1. 数据源审计

### 1.1 宏观数据（正式）
| 指标 | Series ID | 数据源 | 存储 |
|---|---|---|---|
| Growth | INDPRO | ALFRED | `data/PIT/pit_store.parquet` |
| Inflation | CPIAUCSL | ALFRED | `data/PIT/pit_store.parquet` |

- 主模型用 CPIAUCSL（未替换成 CPIAUCNS）。
- 全部宏观信号来自 PITStore，绝不读取原 Excel `gsig/csig/g_yoy/c_yoy`。

### 1.2 禁止路径检查
| 路径 | 状态 | 证据 |
|---|---|---|
| `obs_month = decision_month - 2` | 已排除 | `build_real_pit_scheme_a.py` 无此逻辑 |
| `gsig = g_yoy.shift(2)` | 已排除 | 未使用 |
| 原 Excel gsig/csig/g_yoy/c_yoy | 已排除 | `load_etf_panel()` 只映射 Month+6资产列 |
| 2026 Latest Vintage 补齐 | 已排除 | `get_snapshot` 严格 vintage_date<=asof |
| `get()` 跨 vintage 拼接 | 已排除 | `real_pit_signal()` 用单 vintage YoY |

### 1.3 反向追溯验证
从 `Scheme_A_Real_PIT_Regime_Classification.csv` 反向验证：
- 每个月的 Growth/Inflation Vintage 均存在且 `vintage_date <= decision_date`。
- **vintage > decision_date 次数 = 0**（无未来信息泄露）。
- 全部信号来自 PITStore（非 Excel）。

## 2. 校准期数据审计（2005-01 ~ 2012-12，96 决策月）

### 2.1 有效样本
| 指标 | 有效 | 缺失 | 观察范围 |
|---|---:|---:|---|
| Growth YoY | **96/96** | 0 | 2004-11 ~ 2012-10 |
| Inflation YoY | **96/96** | 0 | 2004-11 ~ 2012-10 |

**96/96 有效**——因校准用逐月 as-of（每月该月 1 号的 vintage），且已补充 2003 年数据（2004-11 的基期 2003-11 可得）。

### 2.2 观测月份与数据新鲜度（校准期）
- 每个决策月 D（月初），Growth/Inflation 的 latest obs = D-2 月（age=2m）。
- 这是因为 INDPRO/CPI 的发布滞后约 2 个月（月末 vintage 含最新 obs）。
- 校准期无发布延迟（2005-2012 正常发布）。

### 2.3 校准期每月信号示例
| 决策月 | Growth obs | Inflation obs | Growth YoY | Inflation YoY |
|---|---|---|---|---|
| 2005-01 | 2004-11 | 2004-11 | 0.038160 | 0.028100 |
| 2005-02 | 2004-12 | 2004-12 | 0.043590 | 0.030100 |
| ... | ... | ... | ... | ... |

## 3. 回测期数据审计（2013-01 ~ 2025-12，156 决策月）

### 3.1 Regime 可判定性
- **156/156 个月 Regime 可判定**（无 None）。
- 旧 t-2 方法有 2 个月（2025-11/12）Regime=None（信号缺失）；新方法 0 个月（carry forward 延续数据）。

### 3.2 数据发布延迟
| 指标 | age=2m | age=3m | age=4m |
|---|---:|---:|---:|
| Growth | 154 | 1 (2025-11) | 1 (2025-12) |
| Inflation | 155 | 1 (2025-12) | 0 |

**2025-11/12 的发布延迟正确捕获**（政府停摆），处理为 carry forward。

### 3.3 2025 政府停摆处理
| 决策日 | Growth obs/age | Inflation obs/age | Regime |
|---|---|---|---|
| 2025-09 | 2025-07 / 2m | 2025-07 / 2m | Slowdown |
| 2025-10 | 2025-08 / 2m | 2025-08 / 2m | Stagflation |
| 2025-11 | 2025-08 / 3m | 2025-09 / 2m | Stagflation |
| 2025-12 | 2025-08 / 4m | 2025-09 / 3m | Stagflation |

- CPI 2025-10 未插值（未发布则沿用上次）。
- INDPRO 延迟发布按实际 age 处理。
- 未用 2026 年后数据回填。

## 4. 无风险利率与资产收益时间口径

### 4.1 无风险利率
- 历史 Sharpe：`sub[a] - sub['rf']`，`sub['rf']` 为**各历史月自身 rf**（逐月匹配）。
- 验证：无风险月 `next_ret == rf`（误差 0）。
- 未将当前决策月 rf 统一减到过去 60 个月。

### 4.2 资产收益
- 正常月 `next_ret = 0.5*asset1 + 0.5*asset2`（误差 ~1e-17）。
- 无风险月 `next_ret = rf`（误差 0）。

### 4.3 未来信息泄露
- **vintage > decision_date 次数 = 0**。
- 所有信号满足 `vintage_date <= decision_date`。

## 5. Sharpe 输出质量
- insufficient 行 `formal_sharpe` 全为 NaN（不参与排名）。
- 非不足行 `formal_sharpe` 全部有值。
- `raw_sharpe` 保留原始值供诊断。

## 6. 数据质量结论

全部通过：
- ✅ 无未来信息泄露（vintage<=decision 全部成立）
- ✅ 校准 96/96 有效
- ✅ Regime 156/156 可判定
- ✅ 逐月 rf 匹配（无风险月误差 0）
- ✅ 正常月收益 = 0.5a1+0.5a2（误差 ~1e-17）
- ✅ Top2 频率 sum == total_slots
