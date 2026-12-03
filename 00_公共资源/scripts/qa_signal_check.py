# -*- coding: utf-8 -*-
"""QA：验证原 Excel gsig/csig 是否来自 PIT As-of，并生成 PIT 修正信号。"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
from pit_pipeline import PITStore  # noqa: E402

store = PITStore()
ORIGINAL = PROJECT_ROOT / 'Investments_数据集.xlsx'
ASSETS = ['SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU']


def load_panel():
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


def pit_signal_for_decision(decision_month: pd.Timestamp) -> tuple:
    """决策月 m 的信号：宏观 m-2 月 YoY，as-of = m-1 月末。

    返回 (gsig, csig, g_vintage, c_vintage, g_status, c_status)。
    """
    obs_target = decision_month - pd.DateOffset(months=2)
    asof = decision_month - pd.DateOffset(days=1)  # m-1 月末
    g = store.get_yoy('INDPRO', asof, obs_date=obs_target)
    c = store.get_yoy('CPIAUCSL', asof, obs_date=obs_target)
    return (g['yoy'], c['yoy'], g['vintage_date'], c['vintage_date'],
            g['status'], c['status'])


def main():
    d = load_panel()
    rows = []
    for _, r in d.iterrows():
        g, c, gv, cv, gs, cs = pit_signal_for_decision(r['Month'])
        rows.append({'Month': r['Month'], 'excel_gsig': r['gsig'], 'excel_csig': r['csig'],
                     'pit_gsig': g, 'pit_csig': c,
                     'pit_g_vintage': gv, 'pit_c_vintage': cv,
                     'pit_g_status': gs, 'pit_c_status': cs})
    cmp = pd.DataFrame(rows)

    # 对比统计
    gd = cmp[['excel_gsig', 'pit_gsig']].dropna()
    cd = cmp[['excel_csig', 'pit_csig']].dropna()
    print('=== 原 Excel 信号 vs PIT As-of 信号对比 ===')
    print(f'gsig: 有效{len(gd)}, max差 {((gd.excel_gsig-gd.pit_gsig).abs().max()):.6f}, '
          f'mean差 {((gd.excel_gsig-gd.pit_gsig).abs().mean()):.6f}')
    print(f'csig: 有效{len(cd)}, max差 {((cd.excel_csig-cd.pit_csig).abs().max()):.6f}, '
          f'mean差 {((cd.excel_csig-cd.pit_csig).abs().mean()):.6f}')

    # PIT 信号缺失情况
    print('\n=== PIT 信号可得性 ===')
    for col, name in [('pit_gsig', 'INDPRO'), ('pit_csig', 'CPIAUCSL')]:
        miss = cmp[col].isna()
        print(f'  {name} PIT 信号缺失: {int(miss.sum())}/{len(cmp)} 月')
        if miss.sum():
            print('    缺失月份:', cmp.loc[miss, 'Month'].dt.strftime('%Y-%m').tolist())

    # PIT 修正信号与原 Excel 的 Regime 差异（用固定阈值）
    gth, ith = 0.025075, 0.027540

    def reg(g, i):
        if pd.isna(g) or pd.isna(i):
            return None
        if g >= gth and i < ith:
            return 'Expansion'
        if g >= gth and i >= ith:
            return 'Overheating'
        if g < gth and i < ith:
            return 'Slowdown'
        return 'Stagflation'

    cmp['excel_regime'] = [reg(g, i) for g, i in zip(cmp['excel_gsig'], cmp['excel_csig'])]
    cmp['pit_regime'] = [reg(g, i) for g, i in zip(cmp['pit_gsig'], cmp['pit_csig'])]
    both = cmp[cmp['pit_regime'].notna()]
    diff = both['excel_regime'] != both['pit_regime']
    print(f'\n=== Regime 分类差异（PIT vs 原Excel，固定阈值）===')
    print(f'  有效对比 {len(both)} 月, Regime 不同 {int(diff.sum())} 月 ({100*diff.mean():.1f}%)')
    print('  差异月份样本:', both.loc[diff, 'Month'].dt.strftime('%Y-%m').head(15).tolist())

    cmp.to_csv(PROJECT_ROOT / 'data/PIT/PIT_Signal_QA.csv', index=False, encoding='utf-8-sig')
    print('\nSaved data/PIT/PIT_Signal_QA.csv')


if __name__ == '__main__':
    main()
