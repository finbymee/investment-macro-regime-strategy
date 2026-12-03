# Scheme A — Real PIT As-of 最终验证报告

生成时间：2026-11-15

## 1. 正式参数确认

| 参数 | 设置 |
|---|---|
| Macro Data | Real PIT As-of |
| Release Info | Actual Release Date（代理：first_seen_vintage_date） |
| 固定 t-2 | 取消 |
| Calibration | 2005-01 ~ 2012-12（96 月） |
| Threshold | Median，2013-01 冻结 |
| EST_WINDOW | 60 |
| MIN_REGIME_SAMPLES | **8** |
| Backtest | 2013-01 ~ 2025-12 |
| 资产 | SPY, IEF, GLD, XLE, XLK, XLU |
| 配置 | Top2 Sharpe，各 50% |
| 样本不足 | 100% 无风险 |
| Fallback | 不作主模型 |

## 2. 新固定阈值

| 指标 | 阈值 | 有效样本 | 观察范围 |
|---|---:|---:|---|
| Growth | **0.030587** | 96/96 | 2004-11 ~ 2012-10 |
| Inflation | **0.027382** | 96/96 | 2004-11 ~ 2012-10 |

## 3. 2013-2025 Regime 分类（156 决策月）

| Regime | 月数 |
|---|---:|
| Slowdown | 76 |
| Expansion | 31 |
| Stagflation | 28 |
| Overheating | 21 |
| None | 0 |

全部 156 个月可判定（无 None）。

## 4. 样本不足处理（MIN=8）

- 正常配置月：**139**
- 无风险月：**17**（Stagflation 9 + Overheating 8）
- LOW_SAMPLE_WARNING（n=8~11）：**8** 个月

无风险月清单（17）：2017-04, 2018-08, 2018-09, 2021-06~11, 2023-01~08。

## 5. 六 ETF Top2 排名频率

| Regime | 正常月 | 总名额 | 和 | 匹配 |
|---|---:|---:|---:|---|
| Expansion | 31 | 62 | 62 | ✅ |
| Overheating | 13 | 26 | 26 | ✅ |
| Slowdown | 76 | 152 | 152 | ✅ |
| Stagflation | 19 | 38 | 38 | ✅ |

每个 Regime 频率和 = 2×正常月数（全部匹配）。

## 6. 新旧方法对比（旧 t-2+PIT+MIN12 vs 新 Real PIT+MIN8）

### 6.1 阈值
| 指标 | 旧 t-2 | 新 Real PIT | 变化 |
|---|---:|---:|---:|
| Growth | 0.025514 | **0.030587** | +19.9% |
| Inflation | 0.027013 | **0.027382** | +1.4% |

Growth 阈值大幅上调（+19.9%）——因 Real PIT as-of 信号（逐月 vintage）与 t-2 信号（2012 单一快照）不同，导致校准分布右移。

### 6.2 Regime 分类
- **10 个月翻转**（6.4%）：主要为 Expansion→Slowdown（2013-10, 2014-03, 2014-04, 2017-12, 2019-05）和 Stagflation→Slowdown（2025-01, 2025-09）。
- 旧分布 Slowdown 69 / Expansion 35 / Stagflation 28 / Overheating 22。
- 新分布 Slowdown 76 / Expansion 31 / Stagflation 28 / Overheating 21。
- 旧方法 2025-11/12 = None（信号缺失），新方法 = Stagflation（carry forward 处理正确）。

### 6.3 资产选择与配置
- 资产选择变化：**47/156 月**（30.1%）。
- 无风险配置变化：**13/156 月**。
- 旧无风险月 30，新无风险月 17（MIN 从 12→8 减少了无风险月）。

### 6.4 月度收益
- 月度收益差异：最大 0.1056，均值 0.0060，33 个月变化。
- 新方法月度收益均值 0.010790，旧方法 0.011396。

### 6.5 宏观不可得月份
- 旧方法：2 个月（2025-11/12，Regime=None）。
- 新方法：0 个月（carry forward 延续数据，仍能判定）。

### 6.6 数据发布延迟影响
- Growth age>2：2 个月（2025-11/12）。
- Inflation age>2：1 个月（2025-12）。
- 全部因 2025 政府停摆，正确捕获。

## 7. MIN=8 vs MIN=12 敏感性（新方法下）

| MIN | 正常月 | 无风险月 |
|---|---:|---:|
| 8（正式） | 139 | 17 |
| 12（对照） | 131 | 25 |

差异 8 个月（n=8~11 区间，LOW_SAMPLE_WARNING）：2021-12~2022-03（Overheating n=8~11）、2023-09~12（Stagflation n=8~11）。MIN=8 下这些月正常配置，MIN=12 下无风险。

## 8. 数据质量验证汇总

| 检查 | 结果 |
|---|---|
| 未来信息泄露（vintage>decision） | 0 次 ✅ |
| 校准有效样本 | 96/96 ✅ |
| Regime 可判定 | 156/156 ✅ |
| 逐月 rf 匹配 | 无风险月误差 0 ✅ |
| 正常月收益=0.5a1+0.5a2 | 误差 ~1e-17 ✅ |
| Top2 频率和=总名额 | 全部匹配 ✅ |
| Sharpe insufficient 行 NaN | 全部 ✅ |

## 9. 是否具备进入 Task 4 的条件

**结论：具备（数据和方法论层面）。** 理由：
1. 已彻底取消固定 t-2（Real PIT As-of）。
2. 已使用实际可得性（first_seen 代理）。
3. 已区分 Vintage Date 与 Release Date（Release Date 为代理，未伪造）。
4. 两个指标分别确定最新 obs（2025-11/12 显示不同 age）。
5. 无新数据时正确 carry forward。
6. 96 个月校准已按真实 PIT As-of 重建（96/96）。
7. 新阈值 Growth 0.030587 / Inflation 0.027382。
8. 2013-2025 已按新规则重新分类（156/156）。
9. MIN_REGIME_SAMPLES=8 已正式采用。
10. 60 个月窗口和逐月 rf 匹配正确。
11. 2025 停摆处理正确（carry forward，未插值）。
12. 无未来信息泄露。
13. 无指标从 Excel Latest Vintage 读取。

**待确认（用户批准前不进入 Task 4）**：
- 是否接受新阈值（Growth 0.030587 / Inflation 0.027382）与 MIN=8？
- 是否接受 Growth 阈值 +19.9% 的大幅变化（校准信号从 t-2 改为 Real PIT as-of 导致）？
- Release Date 为代理（first_seen_vintage_date），无官方发布日期——是否需要进一步获取官方发布日历？
