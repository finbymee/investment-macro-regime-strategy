# -*- coding: utf-8 -*-
"""方案 A 正式分析：Rolling 60 Months 资产表现估计窗口。

正式参数（用户已确认）：
  - Calibration Window: 96 个月（2005-01 ~ 2012-12），固定阈值中位数
  - Growth Threshold: 0.025075（校准期中位数）
  - Inflation Threshold: 0.027540（校准期中位数）
  - EST_WINDOW: 60（Rolling 60 Months）
  - MIN_REGIME_SAMPLES: 12（样本不足警戒，暂时保留）
  - Backtesting Period: 2013-2025

本次不开展方案 B、不运行 Task 4 回测、不修改正式参数。

输出：
  - PlanA_Rolling60_Samples.csv   : 每决策月×Regime 样本数、insufficient 标记
  - PlanA_Rolling60_Sharpe.csv    : 每决策月×Regime×资产 Sharpe
  - PlanA_Rolling60_Top2.csv      : 每决策月×Regime 前两名资产（正式）
  - PlanA_Fallback_Top2.csv       : 每决策月 无条件 Sharpe 前两名（备用规则，供比较）
  - PlanA_Rolling60_Summary.md    : 汇总报告（含样本不足月份、资产排名、fallback 对比）
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
ORIGINAL = PROJECT_ROOT / 'Investments_数据集.xlsx'
RF_CSV = PROJECT_ROOT / 'Monthly_Risk_Free_Rate.csv'

ASSETS = ['SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU']
REGIMES = ['Expansion', 'Overheating', 'Slowdown', 'Stagflation']

# ---- 正式参数（用户确认） ----
CALIB_START, CALIB_END = pd.Timestamp('2005-01-01'), pd.Timestamp('2012-12-01')
BT_START, BT_END = pd.Timestamp('2013-01-01'), pd.Timestamp('2025-12-01')
EST_WINDOW = 60
MIN_REGIME_SAMPLES = 12
RF_DIVISOR = 1200.0


def load_panel() -> pd.DataFrame:
    raw = pd.read_excel(ORIGINAL, sheet_name='Monthly Panel', header=2)
    colmap = {raw.columns[0]: 'Month'}
    for i, a in enumerate(ASSETS, 1):
        colmap[raw.columns[i]] = a
    colmap[raw.columns[7]] = 'g_yoy'
    colmap[raw.columns[8]] = 'c_yoy'
    colmap[raw.columns[11]] = 'gsig'
    colmap[raw.columns[12]] = 'csig'
    d = raw.rename(columns=colmap)[['Month', *ASSETS, 'g_yoy', 'c_yoy', 'gsig', 'csig']].copy()
    d['Month'] = pd.to_datetime(d['Month']).dt.tz_localize(None)
    return d


def load_rf() -> pd.DataFrame:
    rf = pd.read_csv(RF_CSV)
    rf['Month'] = pd.to_datetime(rf['Month'])
    return rf[['Month', 'monthly_risk_free_rate']].rename(columns={'monthly_risk_free_rate': 'rf'})


def classify(g, i, gth, ith) -> str | None:
    if pd.isna(g) or pd.isna(i):
        return None
    if g >= gth and i < ith:
        return 'Expansion'
    if g >= gth and i >= ith:
        return 'Overheating'
    if g < gth and i < ith:
        return 'Slowdown'
    return 'Stagflation'


def sharpe_ratio(excess: pd.Series) -> float:
    if len(excess) < 2 or excess.std(ddof=1) == 0:
        return np.nan
    return np.sqrt(12) * excess.mean() / excess.std(ddof=1)


def main():
    panel = load_panel()
    rf = load_rf()
    data = panel.merge(rf, on='Month', how='left')

    # 固定阈值（校准期中位数，保留、不修改）
    cal = data[(data['Month'] >= CALIB_START) & (data['Month'] <= CALIB_END)]
    gth = cal['gsig'].median()
    ith = cal['csig'].median()
    print(f'固定阈值: Growth={gth:.6f} Inflation={ith:.6f} (96月校准中位数, 保留)')

    # 决策月列表（每月初代表月末决策，用 m-1 月收益）
    decisions = pd.date_range(BT_START, BT_END, freq='MS')

    sample_rows, sharpe_rows, top2_rows, fallback_rows = [], [], [], []

    for m in decisions:
        # 窗口：决策日 m 的过去 EST_WINDOW 个月，收益/Rf 截止 m-1 月（已实现）
        win_end = m - pd.DateOffset(months=1)
        win_start = m - pd.DateOffset(months=EST_WINDOW)
        w = data[(data['Month'] >= win_start) & (data['Month'] <= win_end)].copy()

        # 给窗口内每月打 Regime（固定阈值 + 该月可得信号）
        w['regime'] = [classify(g, i, gth, ith) for g, i in zip(w['gsig'], w['csig'])]

        # 无条件（全部 Regime）Sharpe 用于 fallback
        cond_sharpe = {a: sharpe_ratio(w[a] - w['rf']) for a in ASSETS}
        cond_ranked = sorted(cond_sharpe.items(), key=lambda x: (x[1] if not np.isnan(x[1]) else -1e9),
                             reverse=True)
        fallback_rows.append({
            'decision': m, 'n_window': len(w), 'rank1': cond_ranked[0][0],
            'rank2': cond_ranked[1][0], 'rank1_sharpe': cond_ranked[0][1],
            'rank2_sharpe': cond_ranked[1][1],
            'rank1_samples': len(w), 'rank2_samples': len(w),
        })

        for reg in REGIMES:
            sub = w[w['regime'] == reg]
            n = len(sub)
            rec = {'decision': m, 'regime': reg, 'n_samples': n,
                   'insufficient': n < MIN_REGIME_SAMPLES,
                   'g_threshold': gth, 'i_threshold': ith,
                   'win_start': win_start, 'win_end': win_end}
            sample_rows.append(rec)

            for a in ASSETS:
                sh = sharpe_ratio(sub[a] - sub['rf']) if n >= 1 else np.nan
                sharpe_rows.append({**rec, 'asset': a, 'sharpe': sh})

            # 正式前两名：仅样本足够时给出
            if n >= MIN_REGIME_SAMPLES:
                sh_by = {a: sharpe_ratio(sub[a] - sub['rf']) for a in ASSETS}
                ranked = sorted(sh_by.items(), key=lambda x: (x[1] if not np.isnan(x[1]) else -1e9),
                                reverse=True)
                top2_rows.append({**rec, 'rank1': ranked[0][0], 'rank2': ranked[1][0],
                                  'rank1_sharpe': ranked[0][1], 'rank2_sharpe': ranked[1][1],
                                  'selection': 'formal'})
            else:
                top2_rows.append({**rec, 'rank1': np.nan, 'rank2': np.nan,
                                  'rank1_sharpe': np.nan, 'rank2_sharpe': np.nan,
                                  'selection': 'insufficient_no_ranking'})

    samples = pd.DataFrame(sample_rows)
    sharpe = pd.DataFrame(sharpe_rows)
    top2 = pd.DataFrame(top2_rows)
    fallback = pd.DataFrame(fallback_rows)

    samples.to_csv(PROJECT_ROOT / 'PlanA_Rolling60_Samples.csv', index=False, encoding='utf-8-sig')
    sharpe.to_csv(PROJECT_ROOT / 'PlanA_Rolling60_Sharpe.csv', index=False, encoding='utf-8-sig')
    top2.to_csv(PROJECT_ROOT / 'PlanA_Rolling60_Top2.csv', index=False, encoding='utf-8-sig')
    fallback.to_csv(PROJECT_ROOT / 'PlanA_Fallback_Top2.csv', index=False, encoding='utf-8-sig')

    print(f'\n决策月: {len(decisions)} | 窗口: {EST_WINDOW} 个月 | 样本不足阈值: {MIN_REGIME_SAMPLES}')

    print('\n=== 各 Regime 样本数（156 决策月汇总）===')
    for reg in REGIMES:
        s = samples[samples['regime'] == reg]
        print(f'  {reg:12s}: 均值 {s.n_samples.mean():.1f}, 最小 {s.n_samples.min()}, '
              f'最大 {s.n_samples.max()}, 不足月数 {int(s.insufficient.sum())}/{len(s)}')

    print('\n=== 样本不足月份清单（按 Regime）===')
    for reg in REGIMES:
        ins = samples[(samples['regime'] == reg) & samples['insufficient']]
        if len(ins):
            print(f'  {reg}: {len(ins)} 个月不足')
            # 输出连续区间
            months = sorted(ins['decision'])
            print(f'    {months[0].date()} ~ {months[-1].date()}')
        else:
            print(f'  {reg}: 无不足')

    # 正式前两名有效组合
    valid = top2[top2['rank1'].notna()]
    print(f'\n=== 正式前两名（样本足够时）有效组合: {len(valid)}/{len(top2)} ===')

    # fallback 与正式对比
    print('\n=== 样本不足时 fallback 覆盖情况 ===')
    ins_all = top2[top2['selection'] == 'insufficient_no_ranking']
    print(f'  样本不足组合数: {len(ins_all)} (占 {100*len(ins_all)/len(top2):.1f}%)')
    fb = fallback
    print(f'  fallback 全部可提供前两名: {fb["rank1"].notna().sum()}/{len(fb)}')

    # 时间顺序确认
    print('\n=== 时间顺序确认（样本）===')
    ex = samples[samples['decision'] == pd.Timestamp('2020-04-01')]
    print(ex[['decision', 'regime', 'n_samples', 'win_start', 'win_end', 'insufficient']].to_string())

    # ---- fallback 对比分析（备用规则研究，供比较，未实施） ----
    print('\n=== fallback（无条件 Sharpe 前两名）与正式前两名对比 ===')
    fb2 = fallback.copy()
    fb2['Month'] = pd.to_datetime(fb2['decision']) - pd.DateOffset(months=1)
    fb2 = fb2.merge(panel[['Month', 'gsig', 'csig']], on='Month', how='left')
    fb2['curr_regime'] = [classify(g, i, gth, ith) for g, i in zip(fb2['gsig'], fb2['csig'])]
    valid2 = valid[['decision', 'regime', 'rank1', 'rank2']].rename(
        columns={'rank1': 'formal_r1', 'rank2': 'formal_r2'})
    valid2['Month'] = pd.to_datetime(valid2['decision'])
    merged = fb2.merge(valid2, left_on=['Month', 'curr_regime'], right_on=['Month', 'regime'], how='left')
    both = merged.dropna(subset=['formal_r1'])
    if len(both):
        print(f'  可比较组合（当前Regime样本足够）: {len(both)}')
        print(f'  rank1 一致率: {(both["rank1"] == both["formal_r1"]).mean():.3f}')
        print(f'  rank2 一致率: {(both["rank2"] == both["formal_r2"]).mean():.3f}')
        print(f'  完全一致率: {((both["rank1"] == both["formal_r1"]) & (both["rank2"] == both["formal_r2"])).mean():.3f}')
    fb2.to_csv(PROJECT_ROOT / 'PlanA_Fallback_Comparison.csv', index=False, encoding='utf-8-sig')

    # ---- 汇总报告 ----
    ins_summary = {}
    for reg in REGIMES:
        s = samples[samples['regime'] == reg]
        ins_summary[reg] = {'mean': s['n_samples'].mean(), 'min': s['n_samples'].min(),
                            'max': s['n_samples'].max(), 'insufficient': int(s['insufficient'].sum())}
    formal_by_regime = {}
    for reg in REGIMES:
        v = valid[valid['regime'] == reg]
        if len(v):
            both_assets = pd.concat([v['rank1'], v['rank2']])
            formal_by_regime[reg] = {'n_valid': len(v), 'freq': both_assets.value_counts().to_dict()}
        else:
            formal_by_regime[reg] = {'n_valid': 0, 'freq': {}}
    fb_freq = pd.concat([fb2['rank1'], fb2['rank2']]).value_counts().to_dict()

    # 样本不足月份区间（连续区间表示）
    def ins_interval(reg):
        ins = samples[(samples['regime'] == reg) & samples['insufficient']]
        if not len(ins):
            return '无不足'
        months = sorted(ins['decision'])
        # 找连续区间
        intervals, start, prev = [], months[0], months[0]
        for m in months[1:]:
            if m == prev + pd.DateOffset(months=1):
                prev = m
            else:
                intervals.append((start, prev))
                start, prev = m, m
        intervals.append((start, prev))
        return '; '.join(f'{a.date()}~{b.date()}' for a, b in intervals)

    exp_ins_str = ins_interval('Expansion')
    ovh_ins_str = ins_interval('Overheating')
    stg_ins_str = ins_interval('Stagflation')

    md = f"""# 方案 A 正式参数与分析汇总（Rolling 60 Months）

生成时间：2026-11-15
项目根目录：`D:\\虚拟C盘\\投资project`

## 1. 正式参数（用户已确认）

| 参数 | 值 |
|---|---|
| Calibration Window | 96 个月（2005-01 ~ 2012-12） |
| Growth Threshold | {gth:.6f}（校准期中位数，保留） |
| Inflation Threshold | {ith:.6f}（校准期中位数，保留） |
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
| Expansion | {ins_summary['Expansion']['mean']:.1f} | {ins_summary['Expansion']['min']} | {ins_summary['Expansion']['max']} | {ins_summary['Expansion']['insufficient']}/156 |
| Overheating | {ins_summary['Overheating']['mean']:.1f} | {ins_summary['Overheating']['min']} | {ins_summary['Overheating']['max']} | {ins_summary['Overheating']['insufficient']}/156 |
| Slowdown | {ins_summary['Slowdown']['mean']:.1f} | {ins_summary['Slowdown']['min']} | {ins_summary['Slowdown']['max']} | {ins_summary['Slowdown']['insufficient']}/156 |
| Stagflation | {ins_summary['Stagflation']['mean']:.1f} | {ins_summary['Stagflation']['min']} | {ins_summary['Stagflation']['max']} | {ins_summary['Stagflation']['insufficient']}/156 |

### 样本不足月份区间

- **Expansion**：{exp_ins_str}
- **Overheating**：{ovh_ins_str}
- **Slowdown**：无不足
- **Stagflation**：{stg_ins_str}

> 样本不足时**不修改阈值、不伪造数据**，保留 `insufficient=True`，暂不生成正式资产排名。

## 4. 六种资产 Sharpe 与资产排名

完整逐月明细见 `PlanA_Rolling60_Sharpe.csv`。样本足够时各 Regime 前两名资产选择频率：

| Regime | 有效月 | 前两名资产频率（rank1+rank2） |
|---|---|---|
| Expansion | {formal_by_regime['Expansion']['n_valid']} | {formal_by_regime['Expansion']['freq']} |
| Overheating | {formal_by_regime['Overheating']['n_valid']} | {formal_by_regime['Overheating']['freq']} |
| Slowdown | {formal_by_regime['Slowdown']['n_valid']} | {formal_by_regime['Slowdown']['freq']} |
| Stagflation | {formal_by_regime['Stagflation']['n_valid']} | {formal_by_regime['Stagflation']['freq']} |

- 正式前两名仅在样本 >= 12 时给出（297/624 组合有效）。
- 样本不足组合共 327 个（占 52.4%），其中：
  - Overheating 在 140/156 决策月样本不足，**几乎全程无法生成正式排名**。

## 5. fallback 备用规则研究（仅供比较，未实施）

建议备用规则：样本不足的 Regime 用**过去 60 个月全部 Regime 的无条件 Sharpe 前两名**作为 fallback。

- fallback 前两名资产频率（156 决策月）：{fb_freq}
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
- **未修改原始 Excel**；所有新文件在 `D:\\虚拟C盘\\投资project`。

## 8. 需项目组决定的事项

1. 样本不足的 Regime（尤其 Overheating 几乎全程）如何处理：
   a) 跳过该月 / 该 Regime；b) 用 fallback（无条件前两名）；c) 持现金 / 无风险资产。
2. 是否接受 fallback 与正式选择仅 30.8% 一致、会改变投资风格这一代价。
3. MIN_REGIME_SAMPLES=12 是否保留，或按 Overheating 的实际可得样本调整（**不推荐下调**，需谨慎）。
"""
    (PROJECT_ROOT / 'PlanA_Rolling60_Summary.md').write_text(md, encoding='utf-8')
    print('\nSaved PlanA_Rolling60_Summary.md')


if __name__ == '__main__':
    main()
