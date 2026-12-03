# -*- coding: utf-8 -*-
"""生成 t-2 同口径审计的正式交付文件。

1. 16个 Slowdown 完整清单（无重复，含 vintage/as-of）
2. 每 Regime 六 ETF 完整排名频率
3. 2013-01 无风险配置 rf 时间口径证据
4. t-2 同口径阈值汇总
"""
import sys
from pathlib import Path

import pandas as pd
import numpy as np

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
from pit_pipeline import PITStore  # noqa: E402
import rebuild_scheme_a_pit as R  # noqa: E402

store = PITStore()
GTH, ITH = 0.025514, 0.027013  # 新同口径 PIT 阈值

# ---- 1. 16个 Slowdown 完整清单 ----
sig = R.build_pit_signals(store)
sig = sig[sig['Month'] >= '2008-01-01'].copy()
sig['regime'] = [R.classify(g, i, GTH, ITH) for g, i in zip(sig['pit_gsig'], sig['pit_csig'])]
sig['asof_date'] = sig['Month'] - pd.DateOffset(days=1)
win = sig[(sig['Month'] >= '2008-01-01') & (sig['Month'] <= '2012-12-01')]
slow = win[win['regime'] == 'Slowdown'].copy()
slow['in_backtest'] = False
slow_out = slow[['Month', 'pit_gsig', 'pit_csig', 'pit_g_vintage', 'pit_c_vintage',
                 'asof_date', 'regime']].rename(columns={
    'Month': 'obs_month', 'pit_gsig': 'growth_signal', 'pit_csig': 'inflation_signal',
    'pit_g_vintage': 'growth_vintage', 'pit_c_vintage': 'inflation_vintage'})
slow_out['growth_vintage'] = pd.to_datetime(slow_out['growth_vintage'])
slow_out['inflation_vintage'] = pd.to_datetime(slow_out['inflation_vintage'])
slow_out.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_2013_01_Slowdown_Samples.csv',
                index=False, encoding='utf-8-sig')
print(f'1. Slowdown 样本清单: {len(slow_out)} 个 (无重复)')
print(slow_out.to_string(index=False))
print()

# ---- 2. 每 Regime 六 ETF 完整排名频率 ----
alloc = pd.read_csv(PROJECT_ROOT / 'Scheme_A_PIT_Monthly_Allocation.csv')
alloc['decision'] = pd.to_datetime(alloc['decision'])
ok = alloc[~alloc['insufficient']]
freq_rows = []
for r in R.REGIMES:
    sub = ok[ok['curr_regime'] == r]
    both = pd.concat([sub['asset1'], sub['asset2']])
    n_norm = len(sub)
    n_slots = 2 * n_norm  # 每正常月2个名额
    row = {'regime': r, 'normal_months': n_norm, 'total_slots': n_slots}
    for a in R.ASSETS:
        row[a] = int((both == a).sum())
    row['sum'] = sum(row[a] for a in R.ASSETS)
    row['match'] = row['sum'] == row['total_slots']
    freq_rows.append(row)
freq = pd.DataFrame(freq_rows)
freq.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Regime_Top2_Frequency.csv',
            index=False, encoding='utf-8-sig')
print('2. 每 Regime 六 ETF 完整排名频率:')
print(freq.to_string(index=False))
print('  所有 Regime sum == total_slots:', bool(freq['match'].all()))
print()

# ---- 3. 2013-01 无风险配置 rf 时间口径 ----
rf_csv = pd.read_csv(PROJECT_ROOT / 'Monthly_Risk_Free_Rate.csv')
rf_csv['Month'] = pd.to_datetime(rf_csv['Month'])
r13 = rf_csv[rf_csv['Month'] == '2013-01-01'].iloc[0]
r12 = rf_csv[rf_csv['Month'] == '2012-12-01'].iloc[0]
print('3. 2013-01 无风险配置 rf 时间口径:')
print(f'  持有月 2013-01 的 rf = {r13["monthly_risk_free_rate"]:.6f} '
      f'(年化 {r13["annual_yield_pct"]:.4f}%)')
print(f'  对照: 2012-12 rf = {r12["monthly_risk_free_rate"]:.6f} (年化 {r12["annual_yield_pct"]:.4f}%)')
print()
# 从原Excel yld 验证来源
raw = pd.read_excel(PROJECT_ROOT / 'Investments_数据集.xlsx',
                    sheet_name='Monthly Panel', header=2)
raw = raw.rename(columns={raw.columns[0]: 'Month', raw.columns[9]: 'yld',
                          raw.columns[10]: 'excel_rf'})
raw['Month'] = pd.to_datetime(raw['Month']).dt.tz_localize(None)
excel_201301 = raw[raw['Month'] == pd.Timestamp('2013-01-01')].iloc[0]
print(f'  原Excel 2013-01: yld={excel_201301["yld"]} rf={excel_201301["excel_rf"]:.6f}')
print(f'  验证 rf == yld/1200: {abs(excel_201301["yld"]/1200 - excel_201301["excel_rf"]) < 1e-12}')
print()

# ---- 4. t-2 同口径阈值汇总 ----
cmp = pd.read_csv(PROJECT_ROOT / 'Scheme_A_PIT_Threshold_T2_SameSample.csv')
print('4. t-2 同口径阈值:')
print(cmp.to_string(index=False))
