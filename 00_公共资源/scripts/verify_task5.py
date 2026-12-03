# -*- coding: utf-8 -*-
"""验证 Task5 配置序列：无风险月=rf、正常月=0.5a1+0.5a2、regime/样本量。"""
import pandas as pd
import numpy as np

alloc = pd.read_csv('Scheme_A_Task5_Monthly_Allocation.csv')
alloc['decision_month'] = pd.to_datetime(alloc['decision_month'])
rf = pd.read_csv('Monthly_Risk_Free_Rate.csv')
rf['Month'] = pd.to_datetime(rf['Month'])
rf_map = rf.set_index('Month')['monthly_risk_free_rate']

ASSETS = ['SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU']
etf = pd.read_excel('Investments_数据集.xlsx', sheet_name='Monthly Panel', header=2)
colmap = {etf.columns[0]: 'Month'}
for i, a in enumerate(ASSETS, 1):
    colmap[etf.columns[i]] = a
etf = etf.rename(columns=colmap)[['Month'] + ASSETS]
etf['Month'] = pd.to_datetime(etf['Month']).dt.tz_localize(None)
etf_map = etf.set_index('Month')

print('=== Task5 配置序列验证 (EST=90, MIN=12) ===')
print('总月数:', len(alloc))
print('无风险月:', int(alloc.insufficient.sum()), '| 正常月:', int((~alloc.insufficient).sum()))
print('LOW_SAMPLE_WARNING:', int(alloc.low_sample_warning.sum()))

# 无风险月验证
rf_months = alloc[alloc.insufficient]
err_rf = 0.0
for _, r in rf_months.iterrows():
    exp = rf_map.get(r.decision_month, np.nan)
    err_rf = max(err_rf, abs(r.next_month_return - exp) if not np.isnan(exp) else 0)
print(f'无风险月 next_ret vs rf 最大误差: {err_rf:.2e}')

# 正常月验证
norm = alloc[~alloc.insufficient]
err_norm = 0.0
for _, r in norm.iterrows():
    m = r.decision_month
    if m in etf_map.index:
        exp = 0.5 * etf_map.loc[m, r.asset1] + 0.5 * etf_map.loc[m, r.asset2]
        err_norm = max(err_norm, abs(r.next_month_return - exp))
print(f'正常月 next_ret vs 0.5a1+0.5a2 最大误差: {err_norm:.2e}')

# 样本量与门槛
print('\n样本量分布（正常月）: min', norm.regime_sample_count.min(),
      'max', norm.regime_sample_count.max(),
      'mean', round(norm.regime_sample_count.mean(), 1))
print('正常月样本量 >= 12 全部满足:', bool((norm.regime_sample_count >= 12).all()))

# Regime 分布
print('\nRegime 分布（全部月）:', alloc.current_regime.value_counts().to_dict())
print('Regime 分布（无风险月）:', alloc[alloc.insufficient].current_regime.value_counts().to_dict())

# 对比主模型样本量（EST=60 vs EST=90）
main = pd.read_csv('Scheme_A_Real_PIT_Monthly_Allocation.csv')
main['decision_month'] = pd.to_datetime(main['decision_month'])
print('\n=== 主模型 (EST=60, MIN=8) 样本量对比 ===')
print('主模型正常月样本量: min', main[~main.insufficient].regime_sample_count.min(),
      'max', main[~main.insufficient].regime_sample_count.max())
print('主模型无风险月:', int(main.insufficient.sum()))
# 对比同月的样本量差异（EST=60 vs 90）
print('\n=== EST=60 vs EST=90 同月样本量对比 (抽样) ===')
m60 = main.set_index('decision_month')['regime_sample_count']
m90 = alloc.set_index('decision_month')['regime_sample_count']
for d in ['2013-01-01', '2015-01-01', '2018-01-01', '2020-01-01', '2023-01-01', '2025-01-01']:
    d = pd.Timestamp(d)
    print(f'  {d.strftime("%Y-%m")}: EST60={m60.get(d, "NA")}  EST90={m90.get(d, "NA")}')
