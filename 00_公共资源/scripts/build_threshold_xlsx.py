# -*- coding: utf-8 -*-
"""生成 Scheme_A_PIT_Threshold_Comparison.xlsx：原阈值 vs PIT 新阈值 + 校准 YoY 明细。"""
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

OLD = {'Growth': R.OLD_GTH, 'Inflation': R.OLD_ITH}

# 阈值对比表
cmp_rows = []
for name in ['Growth', 'Inflation']:
    c = cal[name]
    old = OLD[name]
    new = c['threshold']
    cmp_rows.append({
        '指标': name, 'Series_ID': c['sid'],
        '原Latest阈值': old, '新PIT阈值': new,
        '绝对差异': abs(new - old), '相对差异%': abs(new - old) / old * 100,
        '有效样本数': c['n_valid'], '校准月份数': c['n_cal'],
        'Vintage日期': c['vintage'], 'As-of日期': R.CALIB_ASOF,
        '最早有效观测': c['first_obs'], '最晚有效观测': c['last_obs'],
    })
cmp_df = pd.DataFrame(cmp_rows)

# 校准明细（Growth & Inflation 分别 sheet）
with pd.ExcelWriter(PROJECT_ROOT / 'Scheme_A_PIT_Threshold_Comparison.xlsx') as xw:
    cmp_df.to_excel(xw, sheet_name='Threshold Comparison', index=False)
    for name, sid in R.SERIES.items():
        df = cal[name]['df']
        df['series_id'] = sid
        df = df[['series_id', 'obs_date', 'index_level', 'base_obs_date',
                 'base_index_level', 'yoy', 'vintage_date', 'asof_date']]
        df.to_excel(xw, sheet_name=f'{name} YoY Detail', index=False)

print('Saved Scheme_A_PIT_Threshold_Comparison.xlsx')
print(cmp_df.to_string())
