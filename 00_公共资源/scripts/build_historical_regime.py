# -*- coding: utf-8 -*-
"""生成 Scheme_A_PIT_Historical_Regime_2008_2025.csv。

每个历史月的 Regime 使用"该历史月作为决策时点"的 PIT as-of 信号
（即 build_pit_signals 生成的 pit_gsig/pit_csig，as-of = 该月-1月末），
与 compute_downstream 窗口分类完全一致。字段含 Observation Month、
Growth/Inflation Signal、各 vintage、As-of Date、Regime、是否正式回测期。
"""
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
from pit_pipeline import PITStore  # noqa: E402
import rebuild_scheme_a_pit as R  # noqa: E402

store = PITStore()
cal = R.pit_thresholds(store)
gth, ith = cal['Growth']['threshold'], cal['Inflation']['threshold']

# 每个历史月作为决策时点的 PIT as-of 信号
sig = R.build_pit_signals(store)  # 2005-01 ~ 2025-12 每月
sig = sig[sig['Month'] >= '2008-01-01'].copy()  # 2008 起（2013-01 决策需 2008-01 起）

sig['asof_date'] = sig['Month'] - pd.DateOffset(days=1)
sig['regime'] = [R.classify(g, i, gth, ith)
                 for g, i in zip(sig['pit_gsig'], sig['pit_csig'])]
sig['in_backtest'] = sig['Month'] >= '2013-01-01'

out = sig[['Month', 'pit_gsig', 'pit_csig', 'pit_g_vintage', 'pit_c_vintage',
           'asof_date', 'regime', 'in_backtest']].rename(columns={
    'Month': 'obs_month', 'pit_gsig': 'growth_signal', 'pit_csig': 'inflation_signal',
    'pit_g_vintage': 'growth_vintage', 'pit_c_vintage': 'inflation_vintage',
})
out['growth_vintage'] = pd.to_datetime(out['growth_vintage'])
out['inflation_vintage'] = pd.to_datetime(out['inflation_vintage'])
out.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Historical_Regime_2008_2025.csv',
           index=False, encoding='utf-8-sig')

print('Saved Scheme_A_PIT_Historical_Regime_2008_2025.csv')
print('rows', len(out), 'range', out['obs_month'].min().date(), '~', out['obs_month'].max().date())
print('backtest rows', int(out['in_backtest'].sum()), '| pre-2013 rows', int((~out['in_backtest']).sum()))
print('regime dist (full):', out['regime'].value_counts().to_dict())

# 独立复现 2013-01 决策窗口 Slowdown 样本
win = out[(out['obs_month'] >= '2008-01-01') & (out['obs_month'] <= '2012-12-01')]
cur = out[out['obs_month'] == '2013-01-01'].iloc[0]
print('\n2013-01 决策: curr_regime =', cur['regime'])
print('窗口 2008-01~2012-12 (60月) regime 分布:', win['regime'].value_counts().to_dict())
slow = win[win['regime'] == cur['regime']]
print('当前Regime窗口样本数 =', len(slow), '(期望16)')

# 验证当前决策的 vintage 均为该决策时点可得
print('\n2013-01 决策 g_vintage =', pd.to_datetime(cur['growth_vintage']).date(),
      'c_vintage =', pd.to_datetime(cur['inflation_vintage']).date(),
      'asof =', pd.to_datetime(cur['asof_date']).date())
