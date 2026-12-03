# -*- coding: utf-8 -*-
"""Task 5 — 绩效指标 (EST=90, MIN=12) + 对比主模型/基准。"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT))

# Task5 配置
alloc = pd.read_csv(PROJECT_ROOT / 'Scheme_A_Task5_Monthly_Allocation.csv')
alloc['decision_month'] = pd.to_datetime(alloc['decision_month'])
ret = alloc.rename(columns={'decision_month': 'Month'})[['Month', 'next_month_return',
                                                         'current_regime', 'insufficient',
                                                         'regime_sample_count', 'low_sample_warning']]

# rf
rf = pd.read_csv(PROJECT_ROOT / 'Monthly_Risk_Free_Rate.csv')
rf['Month'] = pd.to_datetime(rf['Month'])
df = ret.merge(rf[['Month', 'monthly_risk_free_rate']], on='Month', how='left')
df['excess'] = df['next_month_return'] - df['monthly_risk_free_rate']
df = df.sort_values('Month').reset_index(drop=True)

n = len(df)
years = n / 12.0
df['wealth'] = (1 + df['next_month_return']).cumprod()
total = df['wealth'].iloc[-1]
cagr = total ** (1 / years) - 1
vol = df['next_month_return'].std(ddof=1) * np.sqrt(12)
sharpe = np.sqrt(12) * df['excess'].mean() / df['excess'].std(ddof=1)
running_max = df['wealth'].cummax()
df['drawdown'] = df['wealth'] / running_max - 1
max_dd = df['drawdown'].min()
dd_trough = df['drawdown'].idxmin()
dd_peak = df['wealth'][:dd_trough].idxmax()

print('=' * 72)
print('Task 5 — Scheme A (EST_WINDOW=90, MIN_REGIME_SAMPLES=12) 绩效')
print('=' * 72)
print(f'样本期: {df["Month"].iloc[0].strftime("%Y-%m")} ~ {df["Month"].iloc[-1].strftime("%Y-%m")}  ({n}月, {years:.1f}年)')
print(f'  年化收益 (CAGR):    {cagr:8.4%}')
print(f'  年化波动率:         {vol:8.4%}')
print(f'  夏普比率 (年化):    {sharpe:8.4f}')
print(f'  最大回撤:           {max_dd:8.4%}  ({df.loc[dd_peak,"Month"].strftime("%Y-%m")}~{df.loc[dd_trough,"Month"].strftime("%Y-%m")})')
print(f'  期末累计财富:       {total:8.4f}')
print(f'  平均月度收益:       {df["next_month_return"].mean():8.4%}')
print(f'  中位月度收益:       {df["next_month_return"].median():8.4%}')
print(f'  正收益月: {(df["next_month_return"]>0).sum()} ({df["next_month_return"].gt(0).mean():.0%})')
print(f'  无风险配置月: {int(df["insufficient"].sum())} ({df["insufficient"].mean():.1%})')
print(f'  LOW_SAMPLE_WARNING: {int(df["low_sample_warning"].sum())}')

# 分Regime
print('\n【分 Regime 月度收益】')
for reg in ['Expansion', 'Overheating', 'Slowdown', 'Stagflation']:
    sub = df[df['current_regime'] == reg]
    if len(sub):
        print(f'  {reg:12s}: 月数={len(sub):3d} 平均={sub["next_month_return"].mean():.4%} '
              f'中位={sub["next_month_return"].median():.4%} 正比={(sub["next_month_return"]>0).mean():.0%}')

# ---- 对比主模型 (EST=60, MIN=8) 与基准 ----
print('\n' + '=' * 72)
print('三策略/参数 对比 (Task5 vs 主模型 vs 基准)')
print('=' * 72)

def calc_metrics(series, rf_series):
    r = series.dropna().reset_index(drop=True)
    rf_s = pd.Series(rf_series).reset_index(drop=True)
    w = (1 + r).cumprod()
    tot = w.iloc[-1]
    c = tot ** (12 / len(r)) - 1
    v = r.std(ddof=1) * np.sqrt(12)
    ex = r - rf_s.iloc[:len(r)]
    s = np.sqrt(12) * ex.mean() / ex.std(ddof=1)
    dd = (w / w.cummax() - 1).min()
    return tot, c, v, s, dd

# 主模型
main_alloc = pd.read_csv(PROJECT_ROOT / 'Scheme_A_Real_PIT_Monthly_Allocation.csv')
main_alloc['decision_month'] = pd.to_datetime(main_alloc['decision_month'])
main_ret = main_alloc.set_index('decision_month')['next_month_return']

# Task1 基准
t1 = pd.read_excel(PROJECT_ROOT / 'Task1_Portfolio_Returns.xlsx')
t1['Date'] = pd.to_datetime(t1['Date'], errors='coerce')
t1 = t1.dropna(subset=['Date']).sort_values('Date').reset_index(drop=True)
t1 = t1.set_index('Date')

# rf 对齐
rf_full = pd.read_csv(PROJECT_ROOT / 'Monthly_Risk_Free_Rate.csv')
rf_full['Month'] = pd.to_datetime(rf_full['Month'])
rf_map = rf_full.set_index('Month')['monthly_risk_free_rate']

def metric_line(name, series, months):
    r = series.reindex(months).fillna(0)
    rf_s = months.map(rf_map)
    tot, c, v, s, dd = calc_metrics(r, rf_s)
    print(f'  {name:<26}{c:>8.4%}{v:>9.4%}{s:>8.4f}{dd:>10.4%}{tot:>9.4f}')

months = pd.date_range('2013-01-01', '2025-12-01', freq='MS')
print(f'  {"策略":<26}{"CAGR":>9}{"波动":>9}{"Sharpe":>8}{"最大回撤":>10}{"期末财富":>9}')
metric_line('Task5 (EST=90, MIN=12)', df.set_index('Month')['next_month_return'], months)
metric_line('主模型 (EST=60, MIN=8)', main_ret, months)
metric_line('Equal-Weight', t1['Equal_Weight_Return'], months)
metric_line('Markowitz', t1['Markowitz_Return'], months)

# 保存 Task5 指标 CSV
summary = pd.DataFrame([{
    'Metric': 'Annualized Return', 'Value': cagr, 'Note': f'CAGR {years:.1f}y, EST=90, MIN=12',
}, {'Metric': 'Annualized Volatility', 'Value': vol, 'Note': 'std*√12'},
   {'Metric': 'Sharpe Ratio', 'Value': sharpe, 'Note': '√12*mean(ex)/std(ex)'},
   {'Metric': 'Maximum Drawdown', 'Value': max_dd,
    'Note': f'{df.loc[dd_peak,"Month"].strftime("%Y-%m")}~{df.loc[dd_trough,"Month"].strftime("%Y-%m")}'},
   {'Metric': 'Total Wealth', 'Value': total, 'Note': '1.0起始'},
   {'Metric': 'Mean Monthly', 'Value': df['next_month_return'].mean(), 'Note': ''},
   {'Metric': 'Median Monthly', 'Value': df['next_month_return'].median(), 'Note': ''},
   {'Metric': 'Positive Months', 'Value': df['next_month_return'].gt(0).mean(), 'Note': ''},
   {'Metric': 'Risk-Free Months', 'Value': df['insufficient'].sum(), 'Note': 'MIN=12'}])
summary.to_csv(PROJECT_ROOT / 'Scheme_A_Task5_Metrics.csv', index=False, encoding='utf-8-sig')

# 月度序列
df.to_csv(PROJECT_ROOT / 'Scheme_A_Task5_Monthly_Series.csv', index=False, encoding='utf-8-sig')

# 累计财富图：Task5 vs 主模型 vs 基准
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
plt.rcParams['axes.unicode_minus'] = False

fig, ax = plt.subplots(figsize=(11, 6.5))
# Task5
ax.plot(df['Month'], df['wealth'], linewidth=2.2, color='#1f77b4',
        label='Task5 (EST=90, MIN=12)')
# 主模型
main_w = (1 + main_ret.reindex(months).fillna(0)).cumprod()
ax.plot(months, main_w, linewidth=1.8, color='#9467bd', linestyle='--',
        label='主模型 (EST=60, MIN=8)')
# 基准
for col, label, color in [('Equal_Weight_Return', 'Equal-Weight', '#2ca02c'),
                          ('Markowitz_Return', 'Markowitz', '#ff7f0e')]:
    w = (1 + t1[col].reindex(months).fillna(0)).cumprod()
    ax.plot(months, w, linewidth=1.5, color=color, alpha=0.85, label=label)
ax.axhline(1, color='gray', linestyle=':', linewidth=0.8)
ax.set_ylabel('Cumulative Wealth (×)')
ax.set_title('Task 5 — 稳健性检查 (EST_WINDOW=90, MIN_REGIME_SAMPLES=12) 累计财富', fontsize=13, fontweight='bold')
ax.legend(loc='upper left', framealpha=0.9)
ax.grid(alpha=0.3)
ax.set_xlabel('Month')
plt.tight_layout()
path = PROJECT_ROOT / 'Scheme_A_Task5_Cumulative_Wealth.png'
plt.savefig(path, dpi=150, bbox_inches='tight')
print(f'\nTask5 累计财富图已保存: {path.name}')
print(f'Task5 指标CSV: Scheme_A_Task5_Metrics.csv')
print(f'Task5 月度序列: Scheme_A_Task5_Monthly_Series.csv')
