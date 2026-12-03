# -*- coding: utf-8 -*-
"""Task 5 归因：分离 EST_WINDOW 与 MIN_REGIME_SAMPLES 的影响。

配置组合：
- (EST=60, MIN=8)  主模型
- (EST=90, MIN=8)  仅窗口变化
- (EST=60, MIN=12) 仅门槛变化
- (EST=90, MIN=12) Task5 组合

输出各组合的绩效指标，识别窗口/门槛各自贡献。
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
from pit_pipeline import PITStore

ASSETS = ['SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU']
CALIB_START, CALIB_END = pd.Timestamp('2005-01-01'), pd.Timestamp('2012-12-01')
BT_START, BT_END = pd.Timestamp('2013-01-01'), pd.Timestamp('2025-12-01')

store = PITStore()


def load_etf_panel():
    raw = pd.read_excel(PROJECT_ROOT / 'Investments_数据集.xlsx',
                        sheet_name='Monthly Panel', header=2)
    colmap = {raw.columns[0]: 'Month'}
    for i, a in enumerate(ASSETS, 1):
        colmap[raw.columns[i]] = a
    d = raw.rename(columns=colmap)[['Month'] + ASSETS].copy()
    d['Month'] = pd.to_datetime(d['Month']).dt.tz_localize(None)
    return d


def load_rf():
    rf = pd.read_csv(PROJECT_ROOT / 'Monthly_Risk_Free_Rate.csv')
    rf['Month'] = pd.to_datetime(rf['Month'])
    return rf.rename(columns={'monthly_risk_free_rate': 'rf'})[['Month', 'rf']]


def classify(g, i, gth, ith):
    if pd.isna(g) or pd.isna(i):
        return None
    if g >= gth and i < ith:
        return 'Expansion'
    if g >= gth and i >= ith:
        return 'Overheating'
    if g < gth and i < ith:
        return 'Slowdown'
    return 'Stagflation'


def sharpe_ratio(excess):
    if len(excess) < 2 or excess.std(ddof=1) == 0:
        return np.nan
    return np.sqrt(12) * excess.mean() / excess.std(ddof=1)


def real_pit_signal(sid, D):
    D = pd.Timestamp(D).normalize()
    vs = store.df[(store.df.series_id == sid) & (store.df.vintage_date <= D)]
    if vs.empty:
        return None
    vintage = vs.vintage_date.max()
    snap = vs[vs.vintage_date == vintage].copy()
    valid = snap[snap.value.notna()].sort_values('obs_date')
    if valid.empty:
        return None
    for _, row in valid.iloc[::-1].iterrows():
        obs = row.obs_date
        base_obs = obs - pd.DateOffset(months=12)
        base_row = valid[valid.obs_date == base_obs]
        if len(base_row) and pd.notna(base_row.value.iloc[0]):
            return {'obs_month': obs.to_period('M'), 'yoy': row.value / base_row.value.iloc[0] - 1,
                    'vintage_date': vintage}
    return None


def build_signals(start, end):
    rows = []
    last_g = last_c = None
    for D in pd.date_range(start, end, freq='MS'):
        rec = {'decision_date': D}
        for sid, prefix in [('INDPRO', 'g'), ('CPIAUCSL', 'c')]:
            res = real_pit_signal(sid, D)
            if res is not None:
                if prefix == 'g':
                    last_g = res
                else:
                    last_c = res
                rec[f'{prefix}_yoy'] = res['yoy']
            else:
                src = last_g if prefix == 'g' else last_c
                rec[f'{prefix}_yoy'] = src['yoy'] if src else np.nan
        rows.append(rec)
    return pd.DataFrame(rows)


# 一次性构建信号（与参数无关）
print('构建信号...')
cal_sig = build_signals(CALIB_START, CALIB_END)
gth, ith = cal_sig['g_yoy'].median(), cal_sig['c_yoy'].median()
bt_sig = build_signals(BT_START, BT_END)
bt_sig['regime'] = [classify(g, c, gth, ith) for g, c in zip(bt_sig['g_yoy'], bt_sig['c_yoy'])]
hist_sig = build_signals('2005-01-01', '2012-12-01')
hist_sig['regime'] = [classify(g, c, gth, ith) for g, c in zip(hist_sig['g_yoy'], hist_sig['c_yoy'])]
all_sig = pd.concat([hist_sig, bt_sig], ignore_index=True)
etf = load_etf_panel()
rf = load_rf()
data = etf.merge(rf, on='Month', how='left').merge(
    all_sig[['decision_date', 'regime']], left_on='Month', right_on='decision_date', how='left')

rf_map = rf.set_index('Month')['rf']


def run_config(est, min_n):
    decisions = pd.date_range(BT_START, BT_END, freq='MS')
    rets = []
    for m in decisions:
        win_end = m - pd.DateOffset(months=1)
        win_start = m - pd.DateOffset(months=est)
        w = data[(data['Month'] >= win_start) & (data['Month'] <= win_end)]
        cur = data[data['Month'] == m]
        cr = cur['regime'].iloc[0] if len(cur) else None
        sub = w[w['regime'] == cr] if cr else w.iloc[0:0]
        n_cur = len(sub)
        insuff = (n_cur < min_n) or (cr is None)
        if insuff:
            rets.append(rf_map.get(m, np.nan))
        else:
            sh = {a: sharpe_ratio(sub[a] - sub['rf']) for a in ASSETS}
            ranked = sorted(sh.items(), key=lambda x: (x[1] if not np.isnan(x[1]) else -1e9), reverse=True)
            a1, a2 = ranked[0][0], ranked[1][0]
            rets.append(0.5 * cur[a1].iloc[0] + 0.5 * cur[a2].iloc[0])
    return pd.Series(rets, index=decisions)


def perf(series):
    r = series.dropna()
    w = (1 + r).cumprod()
    tot = w.iloc[-1]
    cagr = tot ** (12 / len(r)) - 1
    vol = r.std(ddof=1) * np.sqrt(12)
    ex = r - series.index.map(rf_map)
    sharpe = np.sqrt(12) * ex.mean() / ex.std(ddof=1)
    dd = (w / w.cummax() - 1).min()
    rf_months = (series.isna()).sum()  # 无风险月
    return cagr, vol, sharpe, dd, tot, rf_months


configs = [(60, 8), (90, 8), (60, 12), (90, 12)]
print(f'\n{"配置":<20}{"CAGR":>9}{"波动":>9}{"Sharpe":>8}{"最大回撤":>10}{"期末财富":>9}{"无风险月":>8}')
results = {}
for est, mn in configs:
    s = run_config(est, mn)
    results[(est, mn)] = s
    c, v, sh, dd, tot, rf_m = perf(s)
    label = f'EST={est},MIN={mn}'
    print(f'  {label:<18}{c:>9.4%}{v:>9.4%}{sh:>8.4f}{dd:>10.4%}{tot:>9.4f}{rf_m:>8d}')

# 归因：窗口效应 (60→90, MIN 固定) 与 门槛效应 (8→12, EST 固定)
print('\n【归因分析】')
for mn in [8, 12]:
    c60, v60, sh60, dd60, t60, _ = perf(results[(60, mn)])
    c90, v90, sh90, dd90, t90, _ = perf(results[(90, mn)])
    print(f'  MIN={mn}: 窗口60→90 → CAGR {c60:.4%}→{c90:.4%} (Δ{c90-c60:+.4%}), '
          f'Sharpe {sh60:.4f}→{sh90:.4f} (Δ{sh90-sh60:+.4f}), 回撤 {dd60:.4%}→{dd90:.4%}')
for est in [60, 90]:
    c8, v8, sh8, dd8, t8, _ = perf(results[(est, 8)])
    c12, v12, sh12, dd12, t12, _ = perf(results[(est, 12)])
    print(f'  EST={est}: MIN 8→12 → CAGR {c8:.4%}→{c12:.4%} (Δ{c12-c8:+.4%}), '
          f'Sharpe {sh8:.4f}→{sh12:.4f} (Δ{sh12-sh8:+.4f}), 回撤 {dd8:.4%}→{dd12:.4%}')

# 保存归因结果
attr = pd.DataFrame([{
    'Config': f'EST={e},MIN={m}',
    'CAGR': perf(results[(e, m)])[0],
    'Volatility': perf(results[(e, m)])[1],
    'Sharpe': perf(results[(e, m)])[2],
    'MaxDD': perf(results[(e, m)])[3],
    'TotalWealth': perf(results[(e, m)])[4],
    'RiskFreeMonths': perf(results[(e, m)])[5],
} for e, m in configs])
attr.to_csv(PROJECT_ROOT / 'Scheme_A_Task5_Attribution.csv', index=False, encoding='utf-8-sig')
print(f'\n归因CSV已保存: Scheme_A_Task5_Attribution.csv')
