# -*- coding: utf-8 -*-
"""Task 4 — Scheme A (Regime-based, fixed window) 绩效指标。

生成年化收益、年化波动、Sharpe、最大回撤、累计财富曲线。
数据：Scheme_A_Real_PIT_Monthly_Allocation.csv (monthly next_month_return)
无风险：Monthly_Risk_Free_Rate.csv (monthly_risk_free_rate, 持有月口径)
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT))

# 加载策略月度收益
alloc = pd.read_csv(PROJECT_ROOT / 'Scheme_A_Real_PIT_Monthly_Allocation.csv')
alloc['decision_month'] = pd.to_datetime(alloc['decision_month'])
ret = alloc[['decision_month', 'next_month_return', 'current_regime',
             'insufficient', 'regime_sample_count']].copy()
ret = ret.rename(columns={'decision_month': 'Month'})

# 加载无风险利率（持有月口径）
rf = pd.read_csv(PROJECT_ROOT / 'Monthly_Risk_Free_Rate.csv')
rf['Month'] = pd.to_datetime(rf['Month'])
rf = rf[['Month', 'monthly_risk_free_rate']]

# 合并
df = ret.merge(rf, on='Month', how='left')
assert df['next_month_return'].notna().all(), '有缺失的月度收益'
df['excess'] = df['next_month_return'] - df['monthly_risk_free_rate']

# 关键：决策月 m 的收益在持有月 m 实现。df['Month'] 即持有月。
df = df.sort_values('Month').reset_index(drop=True)
n = len(df)
years = n / 12.0

# ---- 指标计算 ----
# 累计财富
df['wealth'] = (1 + df['next_month_return']).cumprod()
total_wealth = df['wealth'].iloc[-1]

# 年化收益 (CAGR)
annual_return = total_wealth ** (1 / years) - 1

# 年化波动
annual_vol = df['next_month_return'].std(ddof=1) * np.sqrt(12)

# 夏普 (年化, 用逐月 excess)
if df['excess'].std(ddof=1) == 0:
    sharpe = np.nan
else:
    sharpe = np.sqrt(12) * df['excess'].mean() / df['excess'].std(ddof=1)

# 最大回撤
running_max = df['wealth'].cummax()
df['drawdown'] = df['wealth'] / running_max - 1
max_dd = df['drawdown'].min()
dd_start_idx = df['drawdown'].idxmin()
dd_peak_idx = df['wealth'][:dd_start_idx].idxmax()
dd_start = df.loc[dd_peak_idx, 'Month']
dd_bottom = df.loc[dd_start_idx, 'Month']

# 月度统计
mean_monthly = df['next_month_return'].mean()
median_monthly = df['next_month_return'].median()
pos_months = (df['next_month_return'] > 0).sum()
neg_months = (df['next_month_return'] < 0).sum()

# 分Regime统计
print('=' * 70)
print('Scheme A — Task 3 策略 (Regime-based, 固定窗口 EST_WINDOW=60, MIN=8) 绩效')
print('=' * 70)
print(f'样本期: {df["Month"].iloc[0].strftime("%Y-%m")} ~ {df["Month"].iloc[-1].strftime("%Y-%m")}  ({n} 个月, {years:.1f} 年)')
print(f'\n【核心指标】')
print(f'  年化收益 (CAGR):        {annual_return:8.4%}')
print(f'  年化波动率:             {annual_vol:8.4%}')
print(f'  夏普比率 (年化):        {sharpe:8.4f}')
print(f'  最大回撤:               {max_dd:8.4%}')
print(f'  最大回撤区间:           {dd_start.strftime("%Y-%m")} ~ {dd_bottom.strftime("%Y-%m")}')
print(f'\n【月度统计】')
print(f'  平均月度收益:           {mean_monthly:8.4%}')
print(f'  中位月度收益:           {median_monthly:8.4%}')
print(f'  正收益月: {pos_months} ({pos_months/n:.0%})  负收益月: {neg_months} ({neg_months/n:.0%})')
print(f'  期末累计财富 (1.0起点): {total_wealth:8.4f}')
print(f'  无风险配置月: {int(df["insufficient"].sum())} ({df["insufficient"].mean():.1%})')

# 分Regime收益
print(f'\n【分 Regime 月度收益】')
for reg in ['Expansion', 'Overheating', 'Slowdown', 'Stagflation']:
    sub = df[df['current_regime'] == reg]
    if len(sub):
        print(f'  {reg:12s}: 月数={len(sub):3d} 平均={sub["next_month_return"].mean():.4%} '
              f'中位={sub["next_month_return"].median():.4%} '
              f'正比={(sub["next_month_return"]>0).mean():.0%}')

# ---- 输出 CSV ----
summary = pd.DataFrame([{
    'Metric': 'Annualized Return', 'Value': annual_return,
    'Type': 'Return', 'Note': f'CAGR over {years:.1f}y',
}, {
    'Metric': 'Annualized Volatility', 'Value': annual_vol,
    'Type': 'Risk', 'Note': 'std(monthly)*sqrt(12), ddof=1',
}, {
    'Metric': 'Sharpe Ratio', 'Value': sharpe,
    'Type': 'Risk-adjusted', 'Note': 'sqrt(12)*mean(excess)/std(excess), 逐月rf',
}, {
    'Metric': 'Maximum Drawdown', 'Value': max_dd,
    'Type': 'Risk', 'Note': f'{dd_start.strftime("%Y-%m")}~{dd_bottom.strftime("%Y-%m")}',
}, {
    'Metric': 'Mean Monthly Return', 'Value': mean_monthly,
    'Type': 'Return', 'Note': '',
}, {
    'Metric': 'Median Monthly Return', 'Value': median_monthly,
    'Type': 'Return', 'Note': '',
}, {
    'Metric': 'Total Wealth', 'Value': total_wealth,
    'Type': 'Return', 'Note': '1.0起始',
}, {
    'Metric': 'Positive Months', 'Value': pos_months / n,
    'Type': 'Return', 'Note': f'{pos_months}/{n}',
}, {
    'Metric': 'Risk-Free Allocation Months', 'Value': df['insufficient'].sum(),
    'Type': 'Risk', 'Note': 'n<MIN_REGIME_SAMPLES',
}])
summary.to_csv(PROJECT_ROOT / 'Scheme_A_Task4_Metrics.csv', index=False, encoding='utf-8-sig')

# 月度序列输出（含财富/回撤）
df.to_csv(PROJECT_ROOT / 'Scheme_A_Task4_Monthly_Series.csv', index=False, encoding='utf-8-sig')

# ---- 累计财富图 ----
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
plt.rcParams['axes.unicode_minus'] = False

fig, axes = plt.subplots(2, 1, figsize=(11, 8), sharex=True,
                         gridspec_kw={'height_ratios': [2.5, 1]})

# 上：累计财富
ax = axes[0]
ax.plot(df['Month'], df['wealth'], color='#1f77b4', linewidth=2.2, label='Regime-based (Scheme A)')
ax.fill_between(df['Month'], 1, df['wealth'], alpha=0.10, color='#1f77b4')
# 基准：SPY buy-hold 与 无风险
ax.axhline(1, color='gray', linestyle='--', linewidth=0.8)
ax.set_ylabel('Cumulative Wealth (×)')
ax.set_title('Scheme A — Regime-based Portfolio Cumulative Wealth (2013-2025)', fontsize=13, fontweight='bold')
ax.legend(loc='upper left', framealpha=0.9)
ax.grid(alpha=0.3)

# 下：回撤
ax2 = axes[1]
ax2.fill_between(df['Month'], df['drawdown'], 0, color='#d62728', alpha=0.35)
ax2.plot(df['Month'], df['drawdown'], color='#d62728', linewidth=1.2)
ax2.set_ylabel('Drawdown')
ax2.set_ylim(min(max_dd * 1.3, -0.05), 0.02)
ax2.grid(alpha=0.3)
ax2.set_xlabel('Month')

plt.tight_layout()
chart_path = PROJECT_ROOT / 'Scheme_A_Task4_Cumulative_Wealth.png'
plt.savefig(chart_path, dpi=150, bbox_inches='tight')
print(f'\n累计财富图已保存: {chart_path.name}')
print(f'指标CSV已保存: Scheme_A_Task4_Metrics.csv')
print(f'月度序列已保存: Scheme_A_Task4_Monthly_Series.csv')
