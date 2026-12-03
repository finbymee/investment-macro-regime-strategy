# -*- coding: utf-8 -*-
"""Task 4 — 三策略对比（Equal-Weight / Markowitz / Regime-based Scheme A）。

读取 Task1_Portfolio_Returns.xlsx (Equal_Weight_Return, Markowitz_Return)
与 Scheme_A_Real_PIT_Monthly_Allocation.csv (next_month_return)，
统一对齐 2013-01~2025-12，计算统一指标并生成对比图。
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT))

# ---- 加载 ----
# Task1 基准（Excel 末尾可能有汇总行，需过滤）
t1 = pd.read_excel(PROJECT_ROOT / 'Task1_Portfolio_Returns.xlsx')
t1['Date'] = pd.to_datetime(t1['Date'], errors='coerce')
t1 = t1.dropna(subset=['Date']).copy()
t1 = t1.sort_values('Date').reset_index(drop=True)
t1 = t1.rename(columns={'Date': 'Month'})

# Regime-based (Scheme A)
alloc = pd.read_csv(PROJECT_ROOT / 'Scheme_A_Real_PIT_Monthly_Allocation.csv')
alloc['decision_month'] = pd.to_datetime(alloc['decision_month'])
reg = alloc[['decision_month', 'next_month_return']].rename(columns={'decision_month': 'Month', 'next_month_return': 'Regime_Return'})

# 合并三策略（以 Task1 为基准日期）
df = t1.merge(reg, on='Month', how='outer').sort_values('Month').reset_index(drop=True)
df = df.dropna(subset=['Equal_Weight_Return']).reset_index(drop=True)

# 无风险利率
rf = pd.read_csv(PROJECT_ROOT / 'Monthly_Risk_Free_Rate.csv')
rf['Month'] = pd.to_datetime(rf['Month'])
df = df.merge(rf[['Month', 'monthly_risk_free_rate']], on='Month', how='left')

n = len(df)
years = n / 12.0

# ---- 指标函数 ----
def metrics(name, ret_series):
    r = ret_series.dropna()
    if len(r) == 0:
        return None
    wealth = (1 + r).cumprod()
    total = wealth.iloc[-1]
    cagr = total ** (1 / (len(r) / 12.0)) - 1
    vol = r.std(ddof=1) * np.sqrt(12)
    ex = r - df.loc[r.index, 'monthly_risk_free_rate']
    sharpe = np.sqrt(12) * ex.mean() / ex.std(ddof=1) if ex.std(ddof=1) != 0 else np.nan
    dd = wealth / wealth.cummax() - 1
    max_dd = dd.min()
    dd_trough_idx = dd.idxmin()
    dd_peak_idx = wealth[:dd_trough_idx].idxmax()
    return {
        'Strategy': name, 'Months': len(r),
        'CAGR': cagr, 'AnnVol': vol, 'Sharpe': sharpe,
        'MaxDD': max_dd, 'TotalWealth': total,
        'MeanMonthly': r.mean(), 'MedianMonthly': r.median(),
        'PosMonths': (r > 0).sum(), 'PosRatio': (r > 0).mean(),
        'DD_Peak': df.loc[dd_peak_idx, 'Month'], 'DD_Trough': df.loc[dd_trough_idx, 'Month'],
    }

rows = []
for name, col in [('Equal-Weight', 'Equal_Weight_Return'),
                  ('Markowitz', 'Markowitz_Return'),
                  ('Regime-based (Scheme A)', 'Regime_Return')]:
    m = metrics(name, df[col])
    rows.append(m)

comp = pd.DataFrame(rows)
comp['CAGR'] = comp['CAGR'].astype(float)
comp['AnnVol'] = comp['AnnVol'].astype(float)
comp['Sharpe'] = comp['Sharpe'].astype(float)
comp['MaxDD'] = comp['MaxDD'].astype(float)

print('=' * 78)
print('Task 4 — 三策略对比 (2013-01 ~ 2025-12, 156个月)')
print('=' * 78)
print(f"{'策略':<24}{'CAGR':>9}{'波动':>9}{'Sharpe':>8}{'最大回撤':>10}{'期末财富':>9}{'正比':>7}")
for _, r in comp.iterrows():
    print(f"{r['Strategy']:<24}{r['CAGR']:>9.4%}{r['AnnVol']:>9.4%}"
          f"{r['Sharpe']:>8.4f}{r['MaxDD']:>10.4%}{r['TotalWealth']:>9.4f}{r['PosRatio']:>7.0%}")

# ---- 输出 CSV ----
comp.to_csv(PROJECT_ROOT / 'Scheme_A_Task4_Three_Strategy_Comparison.csv',
            index=False, encoding='utf-8-sig')

# ---- 三策略累计财富图 ----
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
plt.rcParams['axes.unicode_minus'] = False

fig, ax = plt.subplots(figsize=(11, 6.5))
for col, label, color in [('Equal_Weight_Return', 'Equal-Weight', '#2ca02c'),
                          ('Markowitz_Return', 'Markowitz', '#ff7f0e'),
                          ('Regime_Return', 'Regime-based (Scheme A)', '#1f77b4')]:
    w = (1 + df[col]).cumprod()
    ax.plot(df['Month'], w, linewidth=2.0, label=label, color=color)
ax.axhline(1, color='gray', linestyle='--', linewidth=0.8)
ax.set_ylabel('Cumulative Wealth (×)')
ax.set_title('Task 4 — Three Strategies Cumulative Wealth (2013-2025)', fontsize=13, fontweight='bold')
ax.legend(loc='upper left', framealpha=0.9)
ax.grid(alpha=0.3)
ax.set_xlabel('Month')
plt.tight_layout()
path = PROJECT_ROOT / 'Scheme_A_Task4_Three_Strategy_Wealth.png'
plt.savefig(path, dpi=150, bbox_inches='tight')
print(f'\n三策略累计财富图已保存: {path.name}')
print(f'三策略对比CSV已保存: Scheme_A_Task4_Three_Strategy_Comparison.csv')

# 分Regime（仅Scheme A）
print('\n【Regime-based 分 Regime】')
for reg_name in ['Expansion', 'Overheating', 'Slowdown', 'Stagflation']:
    sub = alloc[alloc['current_regime'] == reg_name]
    if len(sub):
        print(f"  {reg_name:12s}: 月数={len(sub):3d} 平均={sub['next_month_return'].mean():.4%} "
              f"正比={(sub['next_month_return']>0).mean():.0%}")
