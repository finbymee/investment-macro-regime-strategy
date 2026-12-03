# -*- coding: utf-8 -*-
"""新旧方法对比：旧 t-2 + PIT + MIN=12 vs 新 Real PIT As-of + MIN=8。"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))

# 旧方法文件（t-2 版本）
old_alloc = pd.read_csv(PROJECT_ROOT / 'Scheme_A_PIT_Monthly_Allocation.csv')
old_alloc['decision'] = pd.to_datetime(old_alloc.decision)
old_reg = pd.read_csv(PROJECT_ROOT / 'Scheme_A_PIT_Regime_Classification.csv')
old_reg['Month'] = pd.to_datetime(old_reg.Month)

# 新方法文件
new_alloc = pd.read_csv(PROJECT_ROOT / 'Scheme_A_Real_PIT_Monthly_Allocation.csv')
new_alloc['decision_month'] = pd.to_datetime(new_alloc.decision_month)
new_reg = pd.read_csv(PROJECT_ROOT / 'Scheme_A_Real_PIT_Regime_Classification.csv')
new_reg['Month'] = pd.to_datetime(new_reg.Month)

print('=' * 70)
print('新旧方法对比')
print('=' * 70)

print('\n[1] 阈值对比')
print(f'  旧 (t-2+PIT+MIN12): Growth=0.025514 Inflation=0.027013')
print(f'  新 (Real PIT+MIN8):  Growth=0.030587 Inflation=0.027382')
print(f'  差异: Growth={0.030587-0.025514:+.6f} (+{(0.030587/0.025514-1)*100:.1f}%) '
      f'Inflation={0.027382-0.027013:+.0006f} (+{(0.027382/0.027013-1)*100:.1f}%)')

print('\n[2] Regime 分类差异 (2013-2025)')
old_r = old_reg.set_index('Month')['regime']
new_r = new_reg.set_index('Month')['regime']
common = old_r.index.intersection(new_r.index)
diff = old_r[common] != new_r[common]
print(f'  对比月数 {len(common)}, Regime 翻转 {int(diff.sum())} ({100*diff.mean():.1f}%)')
print(f'  旧分布: {old_r.value_counts().to_dict()}')
print(f'  新分布: {new_r.value_counts().to_dict()}')
if diff.sum():
    flips = pd.DataFrame({'old': old_r[common][diff], 'new': new_r[common][diff]})
    flips.index = flips.index.strftime('%Y-%m')
    print('  翻转明细:')
    for idx, row in flips.iterrows():
        print(f'    {idx}: {row["old"]} -> {row["new"]}')

print('\n[3] 资产选择差异')
new_sel = new_alloc.set_index('decision_month')[['asset1', 'asset2', 'insufficient']]
old_sel = old_alloc.set_index('decision')[['asset1', 'asset2', 'insufficient']]
asset_diff = ((new_sel.asset1 != old_sel.asset1) | (new_sel.asset2 != old_sel.asset2))
print(f'  资产选择变化月: {int(asset_diff.sum())}/{len(asset_diff)}')
rf_diff = new_sel.insufficient != old_sel.insufficient
print(f'  无风险配置变化月: {int(rf_diff.sum())}/{len(rf_diff)}')
print(f'  旧无风险月: {int(old_sel.insufficient.sum())}')
print(f'  新无风险月: {int(new_sel.insufficient.sum())}')

print('\n[4] 月度收益差异')
m = new_alloc.merge(old_alloc[['decision', 'next_ret']], left_on='decision_month',
                    right_on='decision', suffixes=('_new', '_old'))
m['ret_diff'] = (m.next_month_return - m.next_ret).abs()
print(f'  收益差异: 最大 {m.ret_diff.max():.6f}, 均值 {m.ret_diff.mean():.6f}, 变化月 {int((m.ret_diff>1e-9).sum())}')
print(f'  新方法月度收益均值: {m.next_month_return.mean():.6f}')
print(f'  旧方法月度收益均值: {m.next_ret.mean():.6f}')

print('\n[5] 宏观不可得月')
new_none = new_reg[new_reg.regime.isna()]
print(f'  新方法 regime=None 月: {len(new_none)}')
old_none = old_reg[old_reg.regime.isna()]
print(f'  旧方法 regime=None 月: {len(old_none)}')

print('\n[6] 数据发布延迟影响 (新方法)')
print('  signal_age 分布 (Growth):', new_reg.g_signal_age.value_counts().sort_index().to_dict())
print('  signal_age 分布 (Inflation):', new_reg.c_signal_age.value_counts().sort_index().to_dict())
late_g = new_reg[new_reg.g_signal_age > 2]
late_c = new_reg[new_reg.c_signal_age > 2]
print(f'  Growth age>2 月: {len(late_g)} {late_g.Month.dt.strftime("%Y-%m").tolist() if len(late_g) else ""}')
print(f'  Inflation age>2 月: {len(late_c)} {late_c.Month.dt.strftime("%Y-%m").tolist() if len(late_c) else ""}')

# 保存对比
cmp_rows = []
cmp_rows.append({'item': 'Growth_Threshold', 'old': 0.025514, 'new': 0.030587,
                 'diff': 0.005073, 'note': 't-2 vs Real PIT'})
cmp_rows.append({'item': 'Inflation_Threshold', 'old': 0.027013, 'new': 0.027382,
                 'diff': 0.000369, 'note': 't-2 vs Real PIT'})
cmp_rows.append({'item': 'Regime_Flips', 'old': int(diff.sum()), 'new': int(diff.sum()),
                 'diff': 0, 'note': '2013-2025 regime changes'})
cmp_rows.append({'item': 'Asset_Selection_Changes', 'old': 0, 'new': int(asset_diff.sum()),
                 'diff': int(asset_diff.sum()), 'note': 'asset selection changes'})
cmp_rows.append({'item': 'RiskFree_Months', 'old': int(old_sel.insufficient.sum()),
                 'new': int(new_sel.insufficient.sum()),
                 'diff': int(new_sel.insufficient.sum()) - int(old_sel.insufficient.sum()),
                 'note': '100% risk-free months'})
cmp_rows.append({'item': 'Monthly_Return_Mean', 'old': m.next_ret.mean(), 'new': m.next_month_return.mean(),
                 'diff': m.next_month_return.mean() - m.next_ret.mean(), 'note': 'average monthly return'})
pd.DataFrame(cmp_rows).to_csv(PROJECT_ROOT / 'Scheme_A_Real_PIT_Old_New_Comparison.csv',
                              index=False, encoding='utf-8-sig')
print('\n对比已保存到 Scheme_A_Real_PIT_Old_New_Comparison.csv')
