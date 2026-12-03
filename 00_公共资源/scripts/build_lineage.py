# -*- coding: utf-8 -*-
"""生成 Scheme_A_Data_Lineage.xlsx：完整数据来源追踪。"""
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')

rows = [
    # (变量, 源文件, Series/字段, Obs日期, Vintage, As-of, 公式, 代码函数, 进入环节)
    ('Calibration Growth', 'data/PIT/pit_store.parquet', 'INDPRO',
     '2005-01~2012-11(有效95月)', '2012-12-31', '2012-12-31',
     'INDPRO_t/INDPRO_(t-12)-1, 单vintage', 'PITStore.get_snapshot+calibration_yoy',
     'Growth Threshold = Median'),
    ('Calibration Inflation', 'data/PIT/pit_store.parquet', 'CPIAUCSL',
     '2005-01~2012-11(有效95月)', '2012-12-31', '2012-12-31',
     'CPIAUCSL_t/CPIAUCSL_(t-12)-1, 单vintage', 'PITStore.get_snapshot+calibration_yoy',
     'Inflation Threshold = Median'),
    ('Growth Signal(2013-2025)', 'data/PIT/pit_store.parquet', 'INDPRO',
     '决策m取obs=m-2', '决策m-1月末', '决策m-1月末',
     'INDPRO_(m-2)/INDPRO_(m-14)-1', 'PITStore.get_yoy(obs_date=m-2, asof=m-1月末)',
     'Regime分类'),
    ('Inflation Signal(2013-2025)', 'data/PIT/pit_store.parquet', 'CPIAUCSL',
     '决策m取obs=m-2', '决策m-1月末', '决策m-1月末',
     'CPIAUCSL_(m-2)/CPIAUCSL_(m-14)-1', 'PITStore.get_yoy(obs_date=m-2, asof=m-1月末)',
     'Regime分类'),
    ('Historical Regime', 'Scheme_A_PIT_Regime_Classification.csv', 'regime',
     '窗口m-60~m-1', '各历史月as-of', '决策m-1月末',
     '四象限分类(g>=gth, i>=ith)', 'classify()', 'Sharpe按Regime分组'),
    ('ETF Returns', 'Investments_数据集.xlsx (Monthly Panel)', 'SPY/IEF/GLD/XLE/XLK/XLU',
     '2005-01~2025-12', '—(非PIT,已审核)', '—',
     '原始月度收益率(十进制)', 'load_etf_panel()', 'Sharpe/组合收益'),
    ('Risk-free Rate', 'Monthly_Risk_Free_Rate.csv', 'monthly_risk_free_rate',
     '2005-01~2025-12', '—(非PIT,已审核)', '决策m取m-1月',
     'Annualized_Yield_Percent/1200', 'load_rf()', 'Sharpe超额/无风险配置'),
    ('Sharpe Ratio', 'Scheme_A_PIT_Final_Sharpe.csv', 'formal_sharpe',
     '窗口m-60~m-1', '各历史月as-of', '决策m-1月末',
     'sqrt(12)*mean(excess)/std(excess), ddof=1', 'sharpe_ratio()', 'Top2排名'),
    ('Monthly Allocation', 'Scheme_A_PIT_Monthly_Allocation.csv', 'asset1/asset2/weight',
     '决策月m', '各历史月as-of', '决策m-1月末',
     'Top2各50%; 样本<12→100%无风险', 'compute_downstream()', '投资组合收益'),
]

df = pd.DataFrame(rows, columns=['Variable', 'Source File', 'Series/Field', 'Observation Date',
                                 'Vintage Date', 'As-of Date', 'Formula', 'Code Function',
                                 'Model Stage'])

# 禁止数据路径审计
forbid = [
    ('原 Excel Monthly Panel.gsig', 'Latest Vintage', '禁止',
     'rebuild_scheme_a_pit.py 的 load_etf_panel() 只映射 Month+6 资产列，'
     '列索引 11/12(gsig/csig) 不进入 colmap', '确认：未被正式宏观信号使用'),
    ('原 Excel Monthly Panel.csig', 'Latest Vintage', '禁止',
     '同上，colmap 不含列 11/12', '确认：未被正式宏观信号使用'),
    ('原 Excel Monthly Panel.g_yoy/c_yoy(列7/8)', 'Latest Vintage', '禁止',
     '同上，colmap 不含列 7/8', '确认：未被正式宏观信号使用'),
    ('Latest Vintage 全样本(2026-11-12 vintage)', 'Latest Vintage', '禁止',
     'get_snapshot(asof) 严格筛选 vintage_date<=asof，校准用 2012-12-31', '确认：不可能使用'),
    ('get() 跨 vintage 拼接', '混合 vintage', '禁止',
     'calibration_yoy 使用 get_snapshot()（单 vintage），不使用 get()', '确认：未被使用'),
    ('Latest Vintage 补齐 2004 基期', 'Latest Vintage', '禁止',
     '2004-01~2004-12 基期在 2012-12-31 vintage 内完整存在(12月,0缺失)，无需补齐', '确认：未补齐'),
    ('2013-01 之后 vintage', '2013+', '禁止',
     'calibration_yoy asof=2012-12-31，get_snapshot 只返回 <=asof 的 vintage', '确认：不可能使用'),
]
fdf = pd.DataFrame(forbid, columns=['Data Path', 'Vintage Type', 'Status',
                                     'Audit Evidence (Code)', 'Audit Result'])

with pd.ExcelWriter(PROJECT_ROOT / 'Scheme_A_Data_Lineage.xlsx') as xw:
    df.to_excel(xw, sheet_name='Variable Lineage', index=False)
    fdf.to_excel(xw, sheet_name='Forbidden Paths Audit', index=False)
print('Saved Scheme_A_Data_Lineage.xlsx  sheets=2 rows', len(df), len(fdf))
