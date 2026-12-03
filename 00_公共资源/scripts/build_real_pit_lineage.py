# -*- coding: utf-8 -*-
"""Real PIT As-of 数据血缘表。"""
import sys
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')

rows = [
    # (变量, 源文件, 序列/字段, 观察月, 发布日期, 截止日, 公式, 代码函数, 模型环节)
    ('Calibration Growth YoY', 'data/PIT/pit_store.parquet', 'INDPRO',
     '决策月-实际最新可得obs', 'first_seen_vintage_date (代理)', '决策月1号',
     'YoY = INDPRO_t/INDPRO_(t-12)-1 (同vintage)',
     'build_real_pit_scheme_a.py::real_pit_signal()', '校准信号'),
    ('Calibration Inflation YoY', 'data/PIT/pit_store.parquet', 'CPIAUCSL',
     '决策月-实际最新可得obs', 'first_seen_vintage_date (代理)', '决策月1号',
     'YoY = CPI_t/CPI_(t-12)-1 (同vintage)',
     'build_real_pit_scheme_a.py::real_pit_signal()', '校准信号'),
    ('Growth Threshold', 'data/PIT/pit_store.parquet', 'INDPRO', '2004-11~2012-10',
     'first_seen (代理)', '2012-12-01', 'Median(2005-01~2012-12 Growth YoY)',
     'build_real_pit_scheme_a.py', '固定阈值'),
    ('Inflation Threshold', 'data/PIT/pit_store.parquet', 'CPIAUCSL', '2004-11~2012-10',
     'first_seen (代理)', '2012-12-01', 'Median(2005-01~2012-12 Inflation YoY)',
     'build_real_pit_scheme_a.py', '固定阈值'),
    ('Growth Signal (2013-2025)', 'data/PIT/pit_store.parquet', 'INDPRO',
     '决策月-实际最新可得obs', 'first_seen (代理)', '决策月1号',
     '同vintage YoY; 无新发布则carry forward',
     'build_real_pit_scheme_a.py::build_real_pit_signals()', 'Regime分类'),
    ('Inflation Signal (2013-2025)', 'data/PIT/pit_store.parquet', 'CPIAUCSL',
     '决策月-实际最新可得obs', 'first_seen (代理)', '决策月1号',
     '同vintage YoY; 无新发布则carry forward',
     'build_real_pit_scheme_a.py::build_real_pit_signals()', 'Regime分类'),
    ('Historical Regime', 'data/PIT/pit_store.parquet', 'INDPRO+CPIAUCSL',
     '各历史月最新可得obs', 'first_seen (代理)', '各历史决策月1号',
     'classify(g,c,gth,ith)', 'build_real_pit_scheme_a.py', 'Rolling60窗口'),
    ('ETF Returns', 'Investments_数据集.xlsx (Monthly Panel)', 'SPY,IEF,GLD,XLE,XLK,XLU',
     '每月', '已审计', '-', '原Excel资产列', 'build_real_pit_scheme_a.py::load_etf_panel()', '资产收益'),
    ('Risk-free Rate', 'Monthly_Risk_Free_Rate.csv', 'monthly_risk_free_rate', '每月',
     '已审计', '-', '原数据', 'build_real_pit_scheme_a.py::load_rf()', 'Sharpe/无风险'),
    ('Sharpe Ratio', '计算', '六资产', 'Rolling60', '逐月rf', '-',
     'sqrt(12)*Mean(Excess)/Std(Excess); Excess=R_asset-R_f(逐月)',
     'build_real_pit_scheme_a.py::sharpe_ratio()', '资产排名'),
]

df = pd.DataFrame(rows, columns=['Variable', 'Source File', 'Series/Field',
                                 'Observation Month', 'Release Date',
                                 'As-of Date', 'Formula', 'Code Function', 'Model Stage'])

# 禁止路径审计
forbid = [
    ('obs_month = decision_month - 2', '固定 t-2', '禁止',
     'build_real_pit_scheme_a.py 无此逻辑; 改用 real_pit_signal() 动态确定', '已排除'),
    ('gsig = g_yoy.shift(2)', '固定 t-2 滞后', '禁止',
     '未使用; 用 PIT as-of 信号', '已排除'),
    ('原 Excel gsig/csig/g_yoy/c_yoy', 'Latest Vintage', '禁止',
     'build_real_pit_scheme_a.py 的 load_etf_panel() 只映射 Month+6资产列', '已排除'),
    ('2026 Latest Vintage 补齐', 'Latest Vintage', '禁止',
     'get_snapshot 严格 vintage_date<=asof; 校准用逐月 as-of', '已排除'),
    ('get() 跨vintage拼接', '混合vintage', '禁止',
     'real_pit_signal() 用单vintage内 YoY', '已排除'),
]
fdf = pd.DataFrame(forbid, columns=['Data Path', 'Vintage Type', 'Status',
                                    'Audit Evidence (Code)', 'Audit Result'])

with pd.ExcelWriter(PROJECT_ROOT / 'Scheme_A_Real_PIT_Data_Lineage.xlsx') as xw:
    df.to_excel(xw, sheet_name='Variable Lineage', index=False)
    fdf.to_excel(xw, sheet_name='Forbidden Paths', index=False)

print('Saved Scheme_A_Real_PIT_Data_Lineage.xlsx (2 sheets)')
print('Variable rows:', len(df), '| Forbidden rows:', len(fdf))
