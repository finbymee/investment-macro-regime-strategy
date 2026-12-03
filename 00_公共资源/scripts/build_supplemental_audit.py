# -*- coding: utf-8 -*-
"""生成补充审计：审计1三口径结果 + 审计3案例 + 主报告 Scheme_A_PIT_Supplemental_Audit.md。"""
import sys
from pathlib import Path

import pandas as pd
import numpy as np

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
from pit_pipeline import PITStore  # noqa: E402
import rebuild_scheme_a_pit as R  # noqa: E402

store = PITStore()
cal = R.pit_thresholds(store)
gth, ith = cal['Growth']['threshold'], cal['Inflation']['threshold']
OLD_GTH, OLD_ITH = R.OLD_GTH, R.OLD_ITH

# ---- 读取原Excel g_yoy/c_yoy 与 gsig/csig ----
raw = pd.read_excel(PROJECT_ROOT / 'Investments_数据集.xlsx',
                    sheet_name='Monthly Panel', header=2)
raw = raw.rename(columns={raw.columns[7]: 'g_yoy', raw.columns[8]: 'c_yoy',
                          raw.columns[11]: 'gsig', raw.columns[12]: 'csig'})
d = raw[['Month', 'g_yoy', 'c_yoy', 'gsig', 'csig']].copy()
d['Month'] = pd.to_datetime(d['Month']).dt.tz_localize(None)


def latest_median(sid, end_month):
    snap = store.get_snapshot(sid, '2026-11-12')
    s = snap.set_index('obs_date')['value'].sort_index()
    yy = []
    for obs in pd.date_range('2005-01-01', end_month, freq='MS'):
        b = obs - pd.DateOffset(months=12)
        val = s.get(obs, np.nan)
        bv = s.get(b, np.nan)
        if pd.notna(val) and pd.notna(bv):
            yy.append(val / bv - 1)
    return np.median(yy), len(yy)


def pit_median(sid, end_month):
    snap = store.get_snapshot(sid, '2012-12-31')
    s = snap.set_index('obs_date')['value'].sort_index()
    yy = []
    for obs in pd.date_range('2005-01-01', end_month, freq='MS'):
        b = obs - pd.DateOffset(months=12)
        val = s.get(obs, np.nan)
        bv = s.get(b, np.nan)
        if pd.notna(val) and pd.notna(bv):
            yy.append(val / bv - 1)
    return np.median(yy), len(yy)


# ---- 审计1：三口径 ----
audit1_rows = []
for name, sid, ycol, scol in [('Growth', 'INDPRO', 'g_yoy', 'gsig'),
                              ('Inflation', 'CPIAUCSL', 'c_yoy', 'csig')]:
    cal96 = d[d['Month'].between('2005-01-01', '2012-12-01')]
    cal95 = d[d['Month'].between('2005-01-01', '2012-11-01')]
    A, na = latest_median(sid, pd.Timestamp('2012-12-01'))  # Latest 96月
    B, nb = latest_median(sid, pd.Timestamp('2012-11-01'))  # Latest 95月
    C, nc = pit_median(sid, pd.Timestamp('2012-11-01'))      # PIT 95月
    old_rec = cal96[scol].median()                            # 旧记录(gsig t-2滞后 96月)
    audit1_rows.append({
        '指标': name, 'Series_ID': sid,
        'A_Latest_96月': A, 'A_n': na,
        'B_Latest_95月': B, 'B_n': nb,
        'C_PIT_95月': C, 'C_n': nc,
        '旧记录_gsig_t2滞后_96月': old_rec,
        '排除2012-12影响_A_to_B': B - A,
        '历史Vintage修订_B_to_C': C - B,
        '总影响_A_to_C': C - A,
        '旧记录vs_A': old_rec - A,
    })
a1 = pd.DataFrame(audit1_rows)
a1.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Threshold_SameSample.csv',
          index=False, encoding='utf-8-sig')

# ---- 审计3：2013-01 案例 ----
etf = R.load_etf_panel()
rf = R.load_rf()
sig = R.build_pit_signals(store)
data = etf.merge(rf, on='Month', how='left').merge(sig, on='Month', how='left')
m = pd.Timestamp('2013-01-01')
w = data[(data['Month'] >= m - pd.DateOffset(months=60)) &
         (data['Month'] <= m - pd.DateOffset(months=1))].copy()
w['regime'] = [R.classify(g, i, gth, ith) for g, i in zip(w['pit_gsig'], w['pit_csig'])]
sub = w[w['regime'] == 'Slowdown']
rf_csv = pd.read_csv(PROJECT_ROOT / 'Monthly_Risk_Free_Rate.csv')
rf_csv['Month'] = pd.to_datetime(rf_csv['Month'])
rf_csv['annual_yield_pct'] = rf_csv['monthly_risk_free_rate'] * 1200
case = sub.merge(rf_csv[['Month', 'annual_yield_pct', 'monthly_risk_free_rate']],
                 on='Month', how='left')
case['excess_SPY'] = case['SPY'] - case['rf']
case['excess_IEF'] = case['IEF'] - case['rf']
case['excess_GLD'] = case['GLD'] - case['rf']
case['excess_XLE'] = case['XLE'] - case['rf']
case['excess_XLK'] = case['XLK'] - case['rf']
case['excess_XLU'] = case['XLU'] - case['rf']
case = case.sort_values('Month')
case_out = case[['Month', 'regime', 'SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU',
                 'annual_yield_pct', 'monthly_risk_free_rate',
                 'excess_SPY', 'excess_IEF', 'excess_GLD',
                 'excess_XLE', 'excess_XLK', 'excess_XLU']].rename(columns={
    'Month': 'obs_month', 'regime': 'regime',
    'SPY': 'SPY_ret', 'IEF': 'IEF_ret', 'GLD': 'GLD_ret',
    'XLE': 'XLE_ret', 'XLK': 'XLK_ret', 'XLU': 'XLU_ret',
    'annual_yield_pct': 'annual_rf_yield_pct',
    'monthly_risk_free_rate': 'monthly_rf'})
case_out.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Sharpe_RF_2013_01_Case.csv',
                index=False, encoding='utf-8-sig')

# ---- 历史Sharpe用逐月rf vs 误用m-1 rf 对照 ----
ex_correct = sub['SPY'] - sub['rf']
sh_correct = R.sharpe_ratio(ex_correct)
m1_rf = rf[rf['Month'] == '2012-12-01']['rf'].iloc[0]
ex_wrong = sub['SPY'] - m1_rf
sh_wrong = R.sharpe_ratio(ex_wrong)
cur_rf_201301 = rf[rf['Month'] == '2013-01-01']['rf'].iloc[0]

print('=== 审计1: 三口径 ===')
print(a1.to_string(index=False))
print()
print('=== 审计3: 2013-01案例 ===')
print('16个Slowdown月 已保存 Scheme_A_PIT_Sharpe_RF_2013_01_Case.csv')
print(f'历史Sharpe(逐月rf): {sh_correct:.4f} | 误用m-1 rf: {sh_wrong:.4f} | diff={abs(sh_correct-sh_wrong):.4f}')
print(f'2013-01无风险配置rf(持有月m): {cur_rf_201301:.6f} (annual={cur_rf_201301*1200:.4f}%)')
print()
print('=== 审计3: 2013-01案例 连续12月(2009-01~2009-12) ===')
print(case_out[case_out['obs_month'].between('2009-01-01', '2009-12-01')][
    ['obs_month', 'SPY_ret', 'annual_rf_yield_pct', 'monthly_rf', 'excess_SPY']].to_string(index=False))
