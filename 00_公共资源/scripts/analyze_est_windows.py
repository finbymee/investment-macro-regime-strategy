# -*- coding: utf-8 -*-
"""方案 A 估计窗口比较分析：Rolling 36 / Rolling 60 / Expanding。

只分析方案 A：96 个月固定阈值校准期（2005-01~2012-12）保留，不修改阈值。
不提前开展方案 B。不修改正式参数，不运行最终 Task 4 回测。

输出：
  - EstWindow_RegimeSamples.csv  : 每决策月×窗口×Regime 样本数
  - EstWindow_Sharpe.csv         : 每决策月×窗口×Regime×资产 Sharpe
  - EstWindow_Top2.csv           : 每决策月×窗口×Regime 前两名资产
  - EstWindow_Comparison.md      : 比较报告（含稳定性分析）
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

# 方案 A 固定阈值（来自 2005-2012 校准期，与 build_risk_free.py 一致，不修改）
CALIB_START, CALIB_END = pd.Timestamp('2005-01-01'), pd.Timestamp('2012-12-01')
BT_START, BT_END = pd.Timestamp('2013-01-01'), pd.Timestamp('2025-12-01')
MIN_REGIME_SAMPLES = 12   # 样本不足阈值（沿用）
RF_DIVISOR = 1200.0

WINDOWS = {
    'Rolling36': {'type': 'rolling', 'n': 36},
    'Rolling60': {'type': 'rolling', 'n': 60},
    'Expanding': {'type': 'expanding', 'start': pd.Timestamp('2005-01-01')},
}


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


def window_months(decision: pd.Timestamp, win: dict, panel: pd.DataFrame) -> pd.DataFrame:
    """返回估计窗口内的月份（决策日已实现，截止 m-1 月）。"""
    cutoff = decision - pd.offsets.MonthBegin(1)  # 决策日 m，可用到 m-1 月
    if win['type'] == 'rolling':
        start = decision - pd.DateOffset(months=win['n'])
    else:
        start = win['start']
    w = panel[(panel['Month'] >= start) & (panel['Month'] <= cutoff)]
    return w.copy()


def sharpe(returns: pd.Series, rf: pd.Series) -> float:
    """年化 Sharpe：sqrt(12)*mean(excess)/std(excess)，样本标准差 ddof=1。"""
    excess = returns - rf
    if len(excess) < 2 or excess.std(ddof=1) == 0:
        return np.nan
    return np.sqrt(12) * excess.mean() / excess.std(ddof=1)


def compute_all(panel, rf):
    gth = panel[(panel['Month'] >= CALIB_START) & (panel['Month'] <= CALIB_END)]['gsig'].median()
    ith = panel[(panel['Month'] >= CALIB_START) & (panel['Month'] <= CALIB_END)]['csig'].median()
    print(f'固定阈值: Growth={gth:.6f} Inflation={ith:.6f}')

    sample_rows, sharpe_rows, top2_rows = [], [], []
    decisions = pd.date_range(BT_START, BT_END, freq='MS')

    for decision in decisions:
        for wname, wcfg in WINDOWS.items():
            w = window_months(decision, wcfg, panel)
            w = w.merge(rf, on='Month', how='left')
            # 给窗口内每月打 Regime（用固定阈值 + 该月可得信号）
            w['regime'] = [classify(g, i, gth, ith) for g, i in zip(w['gsig'], w['csig'])]

            for reg in REGIMES:
                sub = w[w['regime'] == reg]
                n = len(sub)
                rec = {'decision': decision, 'window': wname, 'regime': reg,
                       'n_samples': n, 'insufficient': n < MIN_REGIME_SAMPLES,
                       'g_threshold': gth, 'i_threshold': ith}
                sample_rows.append(rec)

                if n >= MIN_REGIME_SAMPLES:
                    for a in ASSETS:
                        sh = sharpe(sub[a], sub['rf'])
                        sharpe_rows.append({**rec, 'asset': a, 'sharpe': sh})
                else:
                    for a in ASSETS:
                        sharpe_rows.append({**rec, 'asset': a, 'sharpe': np.nan})

                # 前两名：仅当样本足够
                if n >= MIN_REGIME_SAMPLES:
                    sh_by_asset = {a: sharpe(sub[a], sub['rf']) for a in ASSETS}
                    ranked = sorted(sh_by_asset.items(), key=lambda x: (x[1] if not np.isnan(x[1]) else -1e9),
                                    reverse=True)
                    top1, top2 = ranked[0][0], ranked[1][0]
                    top2_rows.append({**rec, 'rank1': top1, 'rank2': top2,
                                      'rank1_sharpe': ranked[0][1], 'rank2_sharpe': ranked[1][1]})
                else:
                    top2_rows.append({**rec, 'rank1': np.nan, 'rank2': np.nan,
                                      'rank1_sharpe': np.nan, 'rank2_sharpe': np.nan})

    return pd.DataFrame(sample_rows), pd.DataFrame(sharpe_rows), pd.DataFrame(top2_rows)


def main():
    panel = load_panel()
    rf = load_rf()
    samples, sharpe, top2 = compute_all(panel, rf)

    samples.to_csv(PROJECT_ROOT / 'EstWindow_RegimeSamples.csv', index=False, encoding='utf-8-sig')
    sharpe.to_csv(PROJECT_ROOT / 'EstWindow_Sharpe.csv', index=False, encoding='utf-8-sig')
    top2.to_csv(PROJECT_ROOT / 'EstWindow_Top2.csv', index=False, encoding='utf-8-sig')

    # ---- 稳定性分析 ----
    # 1. 各窗口：样本不足占比
    print('\n=== 各窗口样本不足占比（全部Regime×决策月）===')
    for wname in WINDOWS:
        s = samples[samples['window'] == wname]
        print(f'  {wname}: 决策月×Regime 组合 {len(s)}, 样本不足 {int(s["insufficient"].sum())} '
              f'({100*s["insufficient"].mean():.1f}%)')

    # 2. 各窗口：样本数分布（按 Regime）
    print('\n=== 各窗口 Regime 平均样本数 ===')
    for wname in WINDOWS:
        s = samples[samples['window'] == wname]
        avg = s.groupby('regime')['n_samples'].mean().round(1)
        print(f'  {wname}: ' + ', '.join(f'{k}={v}' for k, v in avg.items()))

    # 3. 前两名稳定性：同决策月跨窗口的一致率
    print('\n=== 前两名资产跨窗口一致率（两两窗口对比）===')
    wn = list(WINDOWS)
    piv = top2.pivot_table(index=['decision', 'regime'], columns='window',
                           values=['rank1', 'rank2'], aggfunc='first')
    for i in range(len(wn)):
        for j in range(i + 1, len(wn)):
            a, b = wn[i], wn[j]
            r1a, r1b = piv[('rank1', a)], piv[('rank1', b)]
            r2a, r2b = piv[('rank2', a)], piv[('rank2', b)]
            both = r1a.notna() & r1b.notna() & r2a.notna() & r2b.notna()
            same_pair = (r1a == r1b) & (r2a == r2b)
            agree = (same_pair & both).sum() / both.sum() if both.sum() else np.nan
            print(f'  {a} vs {b}: 有效月 {int(both.sum())}, 前两名完全一致率 {100*agree:.1f}%')

    # 4. 各窗口 Top2 在全部有效决策月中的选择频率
    print('\n=== 各窗口前两名资产选择频率 ===')
    for wname in WINDOWS:
        t = top2[top2['window'] == wname]
        valid = t[t['rank1'].notna()]
        freq = pd.concat([valid['rank1'], valid['rank2']]).value_counts()
        print(f'  {wname}: ' + ', '.join(f'{k}={v}' for k, v in freq.items()))

    # 5. 平均前两名 Sharpe
    print('\n=== 各窗口平均前两名 Sharpe（有效月）===')
    for wname in WINDOWS:
        t = top2[top2['window'] == wname]
        valid = t[t['rank1_sharpe'].notna()]
        print(f'  {wname}: rank1_avg={valid["rank1_sharpe"].mean():.4f} '
              f'rank2_avg={valid["rank2_sharpe"].mean():.4f}, 有效月 {len(valid)}')


if __name__ == '__main__':
    main()
