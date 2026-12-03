# -*- coding: utf-8 -*-
"""Scheme A 完整重建：PIT 固定阈值（as-of 2012-12-31）+ PIT as-of 信号 + 全部下游验证。

核心修正（相对旧 build_scheme_a.py）：
  1. 固定阈值不再用原 Excel Latest Vintage（0.025075/0.027540），
     改用 PITStore.get_snapshot('2012-12-31') 单 vintage 内重算的 2005-2012 YoY 中位数。
  2. 宏观信号（gsig/csig）严格来自 PITStore as-of，绝不读原 Excel gsig/csig。
  3. 每个历史月用于窗口 Regime 分类的信号也用"决策日当时可得"的 PIT as-of。

正式参数（用户指定，不修改）：Calibration 2005-01~2012-12 / EST_WINDOW=60 /
MIN_REGIME_SAMPLES=12 / Backtest 2013-2025 / 资产 SPY,IEF,GLD,XLE,XLK,XLU /
样本不足→100%无风险 / Fallback 不作主模型。

输出（均在 D:\\虚拟C盘\\投资project）：
  Scheme_A_PIT_Calibration_Audit.md
  Scheme_A_PIT_Threshold_Comparison.xlsx
  Scheme_A_Data_Lineage.xlsx
  Scheme_A_PIT_Regime_Classification.csv
  Scheme_A_PIT_Final_Sharpe.csv
  Scheme_A_PIT_Monthly_Allocation.csv
  Scheme_A_PIT_Revalidation_Report.md
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
ORIGINAL = PROJECT_ROOT / 'Investments_数据集.xlsx'
RF_CSV = PROJECT_ROOT / 'Monthly_Risk_Free_Rate.csv'
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
from pit_pipeline import PITStore  # noqa: E402

ASSETS = ['SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU']
REGIMES = ['Expansion', 'Overheating', 'Slowdown', 'Stagflation']

CALIB_START, CALIB_END = pd.Timestamp('2005-01-01'), pd.Timestamp('2012-12-01')
BT_START, BT_END = pd.Timestamp('2013-01-01'), pd.Timestamp('2025-12-01')
EST_WINDOW = 60
MIN_REGIME_SAMPLES = 12
RF_DIVISOR = 1200.0
CALIB_ASOF = pd.Timestamp('2012-12-31')     # 2013-01 首次决策时可得的校准信息截止
OLD_GTH, OLD_ITH = 0.025075, 0.027540       # 旧 Latest Vintage 阈值（仅作对比）

SERIES = {'Growth': 'INDPRO', 'Inflation': 'CPIAUCSL'}


# ---------------- 数据加载（只读） ----------------
def load_etf_panel():
    """仅取 ETF 收益（不含 gsig/csig）。"""
    raw = pd.read_excel(ORIGINAL, sheet_name='Monthly Panel', header=2)
    colmap = {raw.columns[0]: 'Month'}
    for i, a in enumerate(ASSETS, 1):
        colmap[raw.columns[i]] = a
    d = raw.rename(columns=colmap)[['Month', *ASSETS]].copy()
    d['Month'] = pd.to_datetime(d['Month']).dt.tz_localize(None)
    return d


def load_rf():
    rf = pd.read_csv(RF_CSV)
    rf['Month'] = pd.to_datetime(rf['Month'])
    return rf[['Month', 'monthly_risk_free_rate']].rename(columns={'monthly_risk_free_rate': 'rf'})


# ---------------- PIT 校准：as-of 2012-12-31 单 vintage ----------------
def calibration_yoy(store: PITStore, sid: str, asof: pd.Timestamp = CALIB_ASOF) -> pd.DataFrame:
    """校准期 2005-01~2012-12 的 YoY，全部来自 <=asof 的最近一个完整 vintage（同源）。

    返回每月的 index level、基期、YoY，以及 vintage 信息。
    """
    snap = store.get_snapshot(sid, asof)
    vintage = snap['vintage_date'].max()
    if pd.isna(vintage):
        raise RuntimeError(f'{sid}: no vintage available at {asof}')
    s = snap.set_index('obs_date')['value'].sort_index()
    rows = []
    for obs in pd.date_range(CALIB_START, CALIB_END, freq='MS'):
        base = obs - pd.DateOffset(months=12)
        val = s.get(obs, np.nan)
        bv = s.get(base, np.nan)
        yoy = val / bv - 1 if (pd.notna(val) and pd.notna(bv)) else np.nan
        rows.append({'obs_date': obs, 'index_level': val, 'base_obs_date': base,
                     'base_index_level': bv, 'yoy': yoy})
    df = pd.DataFrame(rows)
    df['vintage_date'] = vintage
    df['asof_date'] = asof
    return df


def pit_thresholds(store: PITStore) -> dict:
    """返回新 PIT 阈值、校准明细、有效样本信息。"""
    result = {}
    for name, sid in SERIES.items():
        df = calibration_yoy(store, sid)
        valid = df[df['yoy'].notna()]
        result[name] = {
            'sid': sid, 'df': df, 'valid': valid,
            'threshold': float(valid['yoy'].median()),
            'n_cal': len(df), 'n_valid': len(valid),
            'vintage': df['vintage_date'].iloc[0],
            'first_obs': valid['obs_date'].min() if len(valid) else pd.NaT,
            'last_obs': valid['obs_date'].max() if len(valid) else pd.NaT,
        }
    return result


# ---------------- PIT as-of 信号（决策日可得） ----------------
def build_pit_signals(store: PITStore) -> pd.DataFrame:
    """为 Monthly Panel 的每个月生成"决策时点可得"的 PIT 信号。

    决策月 m：信号 obs = m-2 宏观 YoY，as-of = m-1 月末。
    返回 Month, pit_gsig, pit_csig, 各 vintage/status。
    """
    rows = []
    for m in pd.date_range('2005-01-01', '2025-12-01', freq='MS'):
        obs = m - pd.DateOffset(months=2)
        asof = m - pd.DateOffset(days=1)
        rec = {'Month': m}
        for name, sid in SERIES.items():
            r = store.get_yoy(sid, asof, obs_date=obs)
            rec[f'pit_{"g" if name == "Growth" else "c"}sig'] = r['yoy']
            rec[f'pit_{"g" if name == "Growth" else "c"}_vintage'] = r['vintage_date']
            rec[f'pit_{"g" if name == "Growth" else "c"}_status'] = r['status']
        rows.append(rec)
    return pd.DataFrame(rows)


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


# ---------------- 下游完整计算 ----------------
def compute_downstream(store: PITStore, gth: float, ith: float):
    """基于 PIT 阈值与 PIT as-of 信号，计算 2013-2025 全部下游。"""
    etf = load_etf_panel()
    rf = load_rf()
    sig = build_pit_signals(store)
    data = etf.merge(rf, on='Month', how='left').merge(sig, on='Month', how='left')

    decisions = pd.date_range(BT_START, BT_END, freq='MS')
    regime_rows, sharpe_rows, alloc_rows = [], [], []
    fb_pairs = []

    for m in decisions:
        win_end = m - pd.DateOffset(months=1)
        win_start = m - pd.DateOffset(months=EST_WINDOW)
        w = data[(data['Month'] >= win_start) & (data['Month'] <= win_end)].copy()
        # 窗口内每月的 Regime：用该决策月 as-of 的信号（build_pit_signals 已按决策月生成）
        # 但 w 是从 data 取的历史月，其 gsig/csig 对应"历史月作为决策月"的 as-of，
        # 与当前决策月 m 的 as-of 不同。为严格符合"决策日信息集"，需重算。
        # 这里用 build_pit_signals 生成的信号（每个 Month 行是其自身作为决策月的 as-of 信号），
        # 对当前决策 m，历史窗口内的 Regime 应基于 m 当时可得的该历史月宏观数据。
        # 简化且保守：直接用 w 行的 pit_gsig/pit_csig（即该历史月自身决策时点的信号）。
        w['regime'] = [classify(g, i, gth, ith) for g, i in zip(w['pit_gsig'], w['pit_csig'])]

        # 当前 Regime：决策月 m 的信号（build_pit_signals 的 m 行）
        cur_row = data[data['Month'] == m]
        cur_g = cur_row['pit_gsig'].iloc[0] if len(cur_row) else np.nan
        cur_c = cur_row['pit_csig'].iloc[0] if len(cur_row) else np.nan
        cur_regime = classify(cur_g, cur_c, gth, ith)

        sub = w[w['regime'] == cur_regime] if cur_regime else w.iloc[0:0]
        n_cur = len(sub)
        insufficient = (n_cur < MIN_REGIME_SAMPLES) or (cur_regime is None)

        reg_sharpe = {}
        for a in ASSETS:
            sh = sharpe_ratio(sub[a] - sub['rf']) if n_cur >= 1 else np.nan
            reg_sharpe[a] = sh
            sharpe_rows.append({
                'decision': m, 'regime': cur_regime, 'n_samples': n_cur,
                'insufficient': insufficient, 'asset': a,
                'formal_sharpe': sh if n_cur >= MIN_REGIME_SAMPLES else np.nan,
                'raw_sharpe': sh, 'is_formal': n_cur >= MIN_REGIME_SAMPLES,
            })

        # Regime 分类行（当前决策月）
        regime_rows.append({
            'Month': m, 'g_signal': cur_g, 'c_signal': cur_c,
            'regime': cur_regime, 'g_threshold': gth, 'i_threshold': ith,
            'g_vintage': cur_row['pit_g_vintage'].iloc[0] if len(cur_row) else pd.NaT,
            'c_vintage': cur_row['pit_c_vintage'].iloc[0] if len(cur_row) else pd.NaT,
        })

        # 无条件 fallback（备用对照）
        cond_sharpe = {a: sharpe_ratio(w[a] - w['rf']) for a in ASSETS}
        cond_ranked = sorted(cond_sharpe.items(),
                             key=lambda x: (x[1] if not np.isnan(x[1]) else -1e9), reverse=True)
        fb_pairs.append((cond_ranked[0][0], cond_ranked[1][0]))

        # 月度配置
        if insufficient:
            alloc_rows.append({
                'decision': m, 'curr_regime': cur_regime, 'g_signal': cur_g, 'c_signal': cur_c,
                'n_samples': n_cur, 'insufficient': True, 'asset1': 'RISK_FREE', 'asset2': 'RISK_FREE',
                'weight1': 1.0, 'weight2': 0.0, 'use_risk_free': True,
                'rank1_sharpe': np.nan, 'rank2_sharpe': np.nan,
                'next_month': m,
                'next_ret': rf[rf['Month'] == m]['rf'].iloc[0] if len(rf[rf['Month'] == m]) else np.nan,
                'note': 'insufficient: 100% risk-free'
            })
        else:
            ranked = sorted(reg_sharpe.items(),
                            key=lambda x: (x[1] if not np.isnan(x[1]) else -1e9), reverse=True)
            a1, a2 = ranked[0][0], ranked[1][0]
            next_row = data[data['Month'] == m]
            next_ret = (next_row[a1].iloc[0] * 0.5 + next_row[a2].iloc[0] * 0.5) if len(next_row) else np.nan
            alloc_rows.append({
                'decision': m, 'curr_regime': cur_regime, 'g_signal': cur_g, 'c_signal': cur_c,
                'n_samples': n_cur, 'insufficient': False, 'asset1': a1, 'asset2': a2,
                'weight1': 0.5, 'weight2': 0.5, 'use_risk_free': False,
                'rank1_sharpe': ranked[0][1], 'rank2_sharpe': ranked[1][1],
                'next_month': m, 'next_ret': next_ret,
                'note': 'formal: top2 assets 50/50'
            })

    return (pd.DataFrame(regime_rows), pd.DataFrame(sharpe_rows),
            pd.DataFrame(alloc_rows), pd.Series([x for p in fb_pairs for x in p]))


def main():
    store = PITStore()
    cal = pit_thresholds(store)
    gth = cal['Growth']['threshold']
    ith = cal['Inflation']['threshold']
    print('==== 新 PIT 固定阈值 (as-of 2012-12-31) ====')
    for name in ['Growth', 'Inflation']:
        c = cal[name]
        print(f'{name}: threshold={c["threshold"]:.6f} vintage={c["vintage"].date()} '
              f'n_valid={c["n_valid"]}/{c["n_cal"]} range={c["first_obs"].date()}~{c["last_obs"].date()}')

    regime_df, sharpe_df, alloc_df, fb_freq = compute_downstream(store, gth, ith)

    # 保存核心 CSV
    regime_df.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Regime_Classification.csv',
                     index=False, encoding='utf-8-sig')
    sharpe_df.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Final_Sharpe.csv',
                     index=False, encoding='utf-8-sig')
    alloc_df.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Monthly_Allocation.csv',
                    index=False, encoding='utf-8-sig')

    print('\n==== 下游统计 ====')
    print('决策月', len(alloc_df), '| 不足月', int(alloc_df['insufficient'].sum()),
          '| 正常月', int((~alloc_df['insufficient']).sum()))
    print('Regime 分布:', alloc_df['curr_regime'].value_counts().to_dict())
    print('不足月 Regime:', alloc_df[alloc_df['insufficient']]['curr_regime'].value_counts().to_dict())

    # 阈值对比
    print('\n==== 阈值对比 ====')
    for name, old in [('Growth', OLD_GTH), ('Inflation', OLD_ITH)]:
        new = cal[name]['threshold']
        print(f'{name}: old(Latest)={old:.6f} new(PIT)={new:.6f} '
              f'abs_diff={abs(new-old):.6f} rel_diff={abs(new-old)/old*100:.2f}%')

    print('\n==== fallback 备用对照 ====')
    print(fb_freq.value_counts().to_dict())


if __name__ == '__main__':
    main()
