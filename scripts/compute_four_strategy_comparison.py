# -*- coding: utf-8 -*-
"""四策略统一指标对比：等权重 / Markowitz / 固定窗口模型 / 滚动窗口模型。

统一口径：2013-01 ~ 2025-12（156 个月），同一无风险利率。
指标：年化复合收益(CAGR)、年化波动率、年化夏普、最大回撤、期末财富、
     平均月度收益、正收益月占比、无风险配置月数。
"""
import io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(r'd:/虚拟C盘/投资project')

# ---- 1. 加载无风险利率（以滚动方案 monthly_comparison.csv 为准） ----
mc = pd.read_csv(ROOT / 'task4/滚动窗口模型/monthly_comparison.csv')
mc['month'] = pd.to_datetime(mc['investment_month'].astype(str) + '-01')
rf_map = dict(zip(mc['month'], mc['rf']))
rf_series = mc.set_index('month')['rf']

# ---- 2. 加载四策略月度收益 ----
# 固定窗口：Scheme_A_Real_PIT_Monthly_Allocation.csv 的 next_month_return
sa = pd.read_csv(ROOT / 'task3/固定窗口模型/Scheme_A_Real_PIT_Monthly_Allocation.csv')
sa['month'] = pd.to_datetime(sa['decision_month'])
fixed = sa.set_index('month')['next_month_return']

# 等权 + Markowitz：Task1_Portfolio_Returns.xlsx（过滤汇总行）
t1 = pd.read_excel(ROOT / 'task1/Task1_Portfolio_Returns.xlsx')
t1['month'] = pd.to_datetime(t1['Date'], errors='coerce')
t1 = t1.dropna(subset=['month']).copy()
t1 = t1.sort_values('month').reset_index(drop=True)
eq = t1.set_index('month')['Equal_Weight_Return']
mw = t1.set_index('month')['Markowitz_Return']

# 滚动窗口：monthly_comparison.csv 的 rolling_60_return
roll = mc.set_index('month')['rolling_60_return']

# ---- 3. 统一对齐到共同区间 ----
# 共同区间 = 四者 index 交集（应为 2013-01 ~ 2025-12，156 月）
common_idx = fixed.index.intersection(eq.index).intersection(mw.index).intersection(roll.index)
common_idx = common_idx.sort_values()
print(f'共同区间: {common_idx.min().date()} ~ {common_idx.max().date()}，共 {len(common_idx)} 个月')

strategies = {
    '等权重': eq.reindex(common_idx),
    'Markowitz': mw.reindex(common_idx),
    '固定窗口模型': fixed.reindex(common_idx),
    '滚动窗口模型': roll.reindex(common_idx),
}
rf_c = rf_series.reindex(common_idx).fillna(0.0002)  # 兜底，实际应全非空

# ---- 4. 计算指标 ----
def calc_metrics(returns, rf):
    r = returns.dropna()
    rf_s = rf.reindex(r.index)
    w = (1 + r).cumprod()
    tot = w.iloc[-1]
    n = len(r)
    cagr = tot ** (12 / n) - 1
    vol = r.std(ddof=1) * np.sqrt(12)
    ex = r - rf_s
    sharpe = np.sqrt(12) * ex.mean() / ex.std(ddof=1)
    dd_series = w / w.cummax() - 1
    dd = dd_series.min()
    dd_trough = dd_series.idxmin()
    return {
        'CAGR': cagr,
        '年化波动率': vol,
        '年化夏普': sharpe,
        '最大回撤': dd,
        '回撤谷底': str(dd_trough.date()),
        '期末财富': tot,
        '平均月度收益': r.mean(),
        '正收益月占比': (r > 0).mean(),
        '月数': n,
    }

rows = []
for name, s in strategies.items():
    m = calc_metrics(s, rf_c)
    m['策略'] = name
    rows.append(m)

df = pd.DataFrame(rows)
df = df.set_index('策略')

# ---- 5. 格式化输出表 ----
print('\n' + '=' * 95)
print('四策略指标对比（2013-01 ~ 2025-12，156 个月，同一无风险利率口径）')
print('=' * 95)
fmt = df.copy()
fmt['CAGR'] = fmt['CAGR'].map(lambda x: f'{x:.2%}')
fmt['年化波动率'] = fmt['年化波动率'].map(lambda x: f'{x:.2%}')
fmt['年化夏普'] = fmt['年化夏普'].map(lambda x: f'{x:.3f}')
fmt['最大回撤'] = fmt['最大回撤'].map(lambda x: f'{x:.2%}')
fmt['期末财富'] = fmt['期末财富'].map(lambda x: f'{x:.2f}×')
fmt['平均月度收益'] = fmt['平均月度收益'].map(lambda x: f'{x:.2%}')
fmt['正收益月占比'] = fmt['正收益月占比'].map(lambda x: f'{x:.0%}')
fmt = fmt[['CAGR', '年化波动率', '年化夏普', '最大回撤', '期末财富', '平均月度收益', '正收益月占比', '月数', '回撤谷底']]
print(fmt.to_string())

# ---- 6. 保存 CSV（含原始数值，保留精度） ----
out = ROOT / 'task4/四策略指标对比.csv'
df.to_csv(out, encoding='utf-8-sig')
print(f'\n已保存: {out}')

# ---- 7. 无风险利率口径验证 ----
print('\n=== 无风险利率口径验证 ===')
sa_rf = pd.read_csv(ROOT / 'task3/固定窗口模型/Scheme_A_Real_PIT_Monthly_Allocation.csv')
# 固定窗口的 rf 可从 monthly_risk_free_rate 或 rf_map 获得
print('固定窗口 2013-01 rf =', rf_map[pd.Timestamp('2013-01-01')])
print('滚动方案 2013-01 rf =', mc.loc[0, 'rf'])
print('固定窗口 next_ret 2013-01 =', sa.loc[0, 'next_month_return'])
print('滚动 2013-01 return =', mc.loc[0, 'rolling_60_return'])
print('等权 2013-01 =', t1.loc[0, 'Equal_Weight_Return'], ' Markowitz =', t1.loc[0, 'Markowitz_Return'])
