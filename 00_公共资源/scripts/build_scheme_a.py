# -*- coding: utf-8 -*-
"""方案 A 最终分析：PIT as-of 信号 + Rolling 60 + 固定阈值 + 样本不足→100%无风险。

正式参数（用户确认，不修改）：
  Calibration 96月 / Growth=0.025075 / Inflation=0.027540 / EST_WINDOW=60 /
  MIN_REGIME_SAMPLES=12 / Backtest 2013-2025。

关键修正：gsig/csig 改用 PIT As-of 数据（决策日 m 取 m-2 宏观 YoY，
as-of=m-1 月末），不再用原 Excel Latest Vintage 信号。

样本不足规则：当前 Regime 样本<12 → 当月 100% 无风险资产，
不使用不可靠 Sharpe 排名，不使用 Unconditional Fallback 作主模型。

输出：
  Scheme_A_Final_Sharpe.csv        : 每决策月×Regime×资产 Sharpe（正式值+原始值）
  Scheme_A_Monthly_Allocation.csv  : 每决策月配置（Regime、样本数、insufficient、两资产、权重、是否无风险、下一期收益）
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
ORIGINAL = PROJECT_ROOT / 'Investments_数据集.xlsx'
RF_CSV = PROJECT_ROOT / 'Monthly_Risk_Free_Rate.csv'
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
from pit_pipeline import PITStore  # noqa: E402

ASSETS = ['SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU']
REGIMES = ['Expansion', 'Overheating', 'Slowdown', 'Stagflation']

CALIB_START, CALIB_END = pd.Timestamp('2005-01-01'), pd.Timestamp('2012-12-01')
BT_START, BT_END = pd.Timestamp('2013-01-01'), pd.Timestamp('2025-12-01')
EST_WINDOW = 60
MIN_REGIME_SAMPLES = 12
RF_DIVISOR = 1200.0
GTH, ITH = 0.025075, 0.027540   # 固定阈值（校准期中位数，保留）


def load_panel():
    raw = pd.read_excel(ORIGINAL, sheet_name='Monthly Panel', header=2)
    colmap = {raw.columns[0]: 'Month'}
    for i, a in enumerate(ASSETS, 1):
        colmap[raw.columns[i]] = a
    colmap[raw.columns[7]] = 'g_yoy'
    colmap[raw.columns[8]] = 'c_yoy'
    colmap[raw.columns[11]] = 'excel_gsig'
    colmap[raw.columns[12]] = 'excel_csig'
    d = raw.rename(columns=colmap)[['Month', *ASSETS, 'g_yoy', 'c_yoy', 'excel_gsig', 'excel_csig']].copy()
    d['Month'] = pd.to_datetime(d['Month']).dt.tz_localize(None)
    return d


def load_rf():
    rf = pd.read_csv(RF_CSV)
    rf['Month'] = pd.to_datetime(rf['Month'])
    return rf[['Month', 'monthly_risk_free_rate']].rename(columns={'monthly_risk_free_rate': 'rf'})


def classify(g, i):
    if pd.isna(g) or pd.isna(i):
        return None
    if g >= GTH and i < ITH:
        return 'Expansion'
    if g >= GTH and i >= ITH:
        return 'Overheating'
    if g < GTH and i < ITH:
        return 'Slowdown'
    return 'Stagflation'


def sharpe_ratio(excess):
    if len(excess) < 2 or excess.std(ddof=1) == 0:
        return np.nan
    return np.sqrt(12) * excess.mean() / excess.std(ddof=1)


def pit_signals(store: PITStore, panel: pd.DataFrame) -> pd.DataFrame:
    """用 PIT as-of 生成每个月的 gsig/csig。

    决策月 m（每月初）：信号 = m-2 月宏观 YoY，as-of = m-1 月末。
    即：决策时只用当时已发布（<= m-1 月末 vintage）的 m-2 宏观数据。
    """
    rows = []
    for _, r in panel.iterrows():
        m = r['Month']
        obs = m - pd.DateOffset(months=2)
        asof = m - pd.DateOffset(days=1)
        g = store.get_yoy('INDPRO', asof, obs_date=obs)
        c = store.get_yoy('CPIAUCSL', asof, obs_date=obs)
        rows.append({'Month': m, 'pit_gsig': g['yoy'], 'pit_csig': c['yoy'],
                     'pit_g_vintage': g['vintage_date'], 'pit_c_vintage': c['vintage_date'],
                     'pit_g_status': g['status'], 'pit_c_status': c['status']})
    return pd.DataFrame(rows)


def main():
    store = PITStore()
    panel = load_panel()
    rf = load_rf()
    data = panel.merge(rf, on='Month', how='left')
    sig = pit_signals(store, panel)
    data = data.merge(sig, on='Month', how='left')
    data['gsig'] = data['pit_gsig']      # 用 PIT as-of 信号
    data['csig'] = data['pit_csig']

    decisions = pd.date_range(BT_START, BT_END, freq='MS')
    sharpe_rows, alloc_rows = [], []
    fb_pairs = []

    for m in decisions:
        win_end = m - pd.DateOffset(months=1)
        win_start = m - pd.DateOffset(months=EST_WINDOW)
        w = data[(data['Month'] >= win_start) & (data['Month'] <= win_end)].copy()
        w['regime'] = [classify(g, i) for g, i in zip(w['gsig'], w['csig'])]

        # 当前 Regime（决策月 m，用 m-1 月已实现信号？）
        # 决策 m 月初，当前宏观状态用 m-2 信号（已可得）。用 data 中 m 行的信号。
        cur_row = data[data['Month'] == m]
        cur_regime = classify(cur_row['gsig'].iloc[0], cur_row['csig'].iloc[0]) if len(cur_row) else None
        cur_g = cur_row['gsig'].iloc[0] if len(cur_row) else np.nan
        cur_c = cur_row['csig'].iloc[0] if len(cur_row) else np.nan

        # 无条件 Sharpe（fallback 备用对照，不用于主模型）
        cond_sharpe = {a: sharpe_ratio(w[a] - w['rf']) for a in ASSETS}
        cond_ranked = sorted(cond_sharpe.items(), key=lambda x: (x[1] if not np.isnan(x[1]) else -1e9),
                             reverse=True)
        fb_pairs.append((cond_ranked[0][0], cond_ranked[1][0]))

        # 当前 Regime 的样本数（过去60个月内属于该 Regime 的月份数）
        sub = w[w['regime'] == cur_regime] if cur_regime else w.iloc[0:0]
        n_cur = len(sub)
        insufficient = (n_cur < MIN_REGIME_SAMPLES) or (cur_regime is None)

        # 当前 Regime 下各资产 Sharpe（正式：样本<12 时全为 NaN）
        reg_sharpe = {}
        for a in ASSETS:
            sh = sharpe_ratio(sub[a] - sub['rf']) if n_cur >= 1 else np.nan
            reg_sharpe[a] = sh
            sharpe_rows.append({
                'decision': m, 'regime': cur_regime, 'n_samples': n_cur,
                'insufficient': insufficient, 'asset': a,
                'formal_sharpe': sh if n_cur >= MIN_REGIME_SAMPLES else np.nan,  # 正式值
                'raw_sharpe': sh,                                              # 原始计算值
                'is_formal': n_cur >= MIN_REGIME_SAMPLES,
            })

        # 月度配置
        if insufficient:
            # 样本不足：100% 无风险资产
            alloc_rows.append({
                'decision': m, 'curr_regime': cur_regime, 'g_signal': cur_g, 'c_signal': cur_c,
                'n_samples': n_cur, 'insufficient': True, 'asset1': 'RISK_FREE', 'asset2': 'RISK_FREE',
                'weight1': 1.0, 'weight2': 0.0, 'use_risk_free': True,
                'rank1_sharpe': np.nan, 'rank2_sharpe': np.nan,
                'next_month': m,
                'next_ret': rf[rf['Month'] == m]['rf'].iloc[0] if len(rf[rf['Month'] == m]) else np.nan,
                'note': 'insufficient: 100% risk-free'
            })
        else:
            ranked = sorted(reg_sharpe.items(), key=lambda x: (x[1] if not np.isnan(x[1]) else -1e9),
                            reverse=True)
            a1, a2 = ranked[0][0], ranked[1][0]
            # 下一期（m 月）实际收益：m+1 月的资产收益？持有期 = m 月
            # 决策 m 月初配置，持有 m 月，收益 = 资产 m 月收益
            next_row = data[data['Month'] == m]
            next_ret = (next_row[a1].iloc[0] * 0.5 + next_row[a2].iloc[0] * 0.5) if len(next_row) else np.nan
            alloc_rows.append({
                'decision': m, 'curr_regime': cur_regime, 'g_signal': cur_g, 'c_signal': cur_c,
                'n_samples': n_cur, 'insufficient': False, 'asset1': a1, 'asset2': a2,
                'weight1': 0.5, 'weight2': 0.5, 'use_risk_free': False,
                'rank1_sharpe': ranked[0][1], 'rank2_sharpe': ranked[1][1],
                'next_month': m, 'next_ret': next_ret,
                'note': 'formal: top2 assets 50/50'
            })

    sharpe_df = pd.DataFrame(sharpe_rows)
    alloc_df = pd.DataFrame(alloc_rows)
    sharpe_df.to_csv(PROJECT_ROOT / 'Scheme_A_Final_Sharpe.csv', index=False, encoding='utf-8-sig')
    alloc_df.to_csv(PROJECT_ROOT / 'Scheme_A_Monthly_Allocation.csv', index=False, encoding='utf-8-sig')

    print(f'决策月: {len(decisions)}')
    print(f'Sharpe 行: {len(sharpe_df)}')
    print(f'Allocation 行: {len(alloc_df)}')

    # 统计
    n_ins = int(alloc_df['insufficient'].sum())
    print(f'\n样本不足月份（100%无风险）: {n_ins}/{len(alloc_df)}')
    print('  Regime 分布（不足月份）:', alloc_df[alloc_df.insufficient]['curr_regime'].value_counts().to_dict())
    print('\n当前 Regime 分布（全部决策月）:', alloc_df['curr_regime'].value_counts().to_dict())
    print('\n不足月份清单:')
    ins = alloc_df[alloc_df.insufficient]
    for _, r in ins.iterrows():
        print(f'  {r.decision:%Y-%m}  {r.curr_regime}  样本={r.n_samples}')

    # fallback 对照（备用，不用于主模型）
    print('\n=== Unconditional Fallback 对照（备用，未用于主模型）===')
    fb_freq = pd.Series([x for pair in fb_pairs for x in pair]).value_counts()
    print('  fallback 前两名频率（156 决策月）:', fb_freq.to_dict())


if __name__ == '__main__':
    main()
