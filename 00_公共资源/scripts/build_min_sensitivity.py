# -*- coding: utf-8 -*-
"""MIN_REGIME_SAMPLES=8 vs 12 敏感性对比（正式主模型=8）。"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
import build_real_pit_scheme_a as M

store = M.store
cal_sig = M.build_real_pit_signals(M.CALIB_START, M.CALIB_END)
g_med = cal_sig['g_yoy'].median()
c_med = cal_sig['c_yoy'].median()
bt_sig = M.build_real_pit_signals(M.BT_START, M.BT_END)
bt_sig['regime'] = [M.classify(g, c, g_med, c_med)
                    for g, c in zip(bt_sig['g_yoy'], bt_sig['c_yoy'])]
hist_sig = M.build_real_pit_signals('2005-01-01', '2012-12-01')
hist_sig['regime'] = [M.classify(g, c, g_med, c_med)
                      for g, c in zip(hist_sig['g_yoy'], hist_sig['c_yoy'])]

all_sig = pd.concat([hist_sig, bt_sig], ignore_index=True)
etf = M.load_etf_panel()
rf = M.load_rf()
data = etf.merge(rf, on='Month', how='left').merge(
    all_sig[['decision_date', 'regime']], left_on='Month', right_on='decision_date', how='left')

def run(min_samples):
    decisions = pd.date_range(M.BT_START, M.BT_END, freq='MS')
    rows = []
    for m in decisions:
        win_end = m - pd.DateOffset(months=1)
        win_start = m - pd.DateOffset(months=M.EST_WINDOW)
        w = data[(data['Month'] >= win_start) & (data['Month'] <= win_end)].copy()
        cur = data[data['Month'] == m]
        cur_regime = cur['regime'].iloc[0] if len(cur) else None
        sub = w[w['regime'] == cur_regime] if cur_regime else w.iloc[0:0]
        n = len(sub)
        insuff = (n < min_samples) or (cur_regime is None)
        rows.append({'decision': m, 'regime': cur_regime, 'n': n,
                     'insufficient': insuff,
                     'low_warn': (min_samples <= n <= 11)})
    return pd.DataFrame(rows)

r8 = run(8)
r12 = run(12)

print('=' * 60)
print('MIN_REGIME_SAMPLES 敏感性 (新方法 Real PIT As-of)')
print('=' * 60)
print(f'MIN=8:  正常月={int((~r8.insufficient).sum())} 无风险月={int(r8.insufficient.sum())}')
print(f'MIN=12: 正常月={int((~r12.insufficient).sum())} 无风险月={int(r12.insufficient.sum())}')
print()
print('差异月份（无风险状态变化）:')
diff = r8.insufficient != r12.insufficient
print(f'  变化月: {int(diff.sum())}')
for _, row in r8[diff].iterrows():
    print(f'    {row.decision.strftime("%Y-%m")}: {row.regime} n={row.n} '
          f'MIN8_insuff={row.insufficient} MIN12_insuff={r12.set_index("decision").loc[row.decision,"insufficient"]} '
          f'low_warn={row.low_warn}')
print()
print('n 分布:')
print(f'  n 值分布: {r8.n.value_counts().sort_index().to_dict()}')
print(f'  LOW_WARN (8<=n<=11) 月数: {int(r8.low_warn.sum())}')
