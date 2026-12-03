# -*- coding: utf-8 -*-
"""Scheme A 最终重建：补充 2003 年数据后的 96/96 阈值 + 完整下游。

阈值：Growth=0.025860, Inflation=0.027540 (as-of 2012-12-31, 96/96 有效)。
覆盖输出：Regime_Classification / Final_Sharpe / Monthly_Allocation。
另输出阈值对比与下游差异（相对旧 94/96 阈值 0.025514/0.027013）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
from pit_pipeline import PITStore  # noqa: E402
import rebuild_scheme_a_pit as R  # noqa: E402

store = PITStore()
cal = R.pit_thresholds(store)
gth = cal['Growth']['threshold']
ith = cal['Inflation']['threshold']

print('==== 最终 PIT 阈值 (as-of 2012-12-31, 96/96) ====')
for name in ['Growth', 'Inflation']:
    c = cal[name]
    print(f'{name}: threshold={c["threshold"]:.6f} vintage={c["vintage"].date()} '
          f'n_valid={c["n_valid"]}/{c["n_cal"]} range={c["first_obs"].date()}~{c["last_obs"].date()}')

regime_df, sharpe_df, alloc_df, fb_freq = R.compute_downstream(store, gth, ith)

regime_df.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Regime_Classification.csv',
                 index=False, encoding='utf-8-sig')
sharpe_df.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Final_Sharpe.csv',
                 index=False, encoding='utf-8-sig')
alloc_df.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Monthly_Allocation.csv',
                index=False, encoding='utf-8-sig')

print('\n==== 下游统计 (96/96 阈值) ====')
print('决策月', len(alloc_df), '| 不足月', int(alloc_df['insufficient'].sum()),
      '| 正常月', int((~alloc_df['insufficient']).sum()))
print('Regime 分布:', alloc_df['curr_regime'].value_counts().to_dict())
print('不足月 Regime:', alloc_df[alloc_df['insufficient']]['curr_regime'].value_counts().to_dict())

# 阈值对比
print('\n==== 阈值对比 ====')
rows = []
for name, old94 in [('Growth', 0.025514), ('Inflation', 0.027013)]:
    old96 = 0.025075 if name == 'Growth' else 0.027540
    new = cal[name]['threshold']
    rows.append({'指标': name, '原Latest(96)': old96, '旧PIT94(94)': old94,
                 '新PIT96': new, 'abs_vs_old96': new - old96,
                 'rel_vs_old96': (new - old96) / old96})
cmp = pd.DataFrame(rows)
print(cmp.to_string(index=False))
cmp.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Threshold_Final_96.csv',
           index=False, encoding='utf-8-sig')

# 与旧 94/96 阈值下游对比
print('\n==== 下游差异 (新96阈值 vs 旧94阈值) ====')
old_reg, old_sh, old_alloc, _ = R.compute_downstream(store, 0.025514, 0.027013)
old_alloc['decision'] = pd.to_datetime(old_alloc['decision'])
alloc_df['decision'] = pd.to_datetime(alloc_df['decision'])
diff_asset = ((alloc_df.set_index('decision')[['asset1', 'asset2']]) !=
              (old_alloc.set_index('decision')[['asset1', 'asset2']])).any(axis=1)
diff_rf = alloc_df.set_index('decision')['insufficient'] != old_alloc.set_index('decision')['insufficient']
print('资产选择变化月份:', int(diff_asset.sum()), '/', len(diff_asset))
print('无风险配置变化月份:', int(diff_rf.sum()), '/', len(diff_rf))
if diff_rf.sum():
    print('  无风险变化月:', diff_rf[diff_rf].index.strftime('%Y-%m').tolist())

# 检查 2013-01
r13 = alloc_df[alloc_df['decision'] == '2013-01-01'].iloc[0]
print('\n2013-01:', 'regime=', r13['curr_regime'], 'n=', r13['n_samples'],
      'insuff=', r13['insufficient'], 'assets=', r13['asset1'], '/', r13['asset2'])
