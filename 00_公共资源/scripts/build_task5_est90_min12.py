# -*- coding: utf-8 -*-
"""Task 5 — 变更估计窗口稳健性检查。

与主模型 (Real PIT As-of) 唯一区别：
- EST_WINDOW: 60 → 90
- MIN_REGIME_SAMPLES: 8 → 12
- 阈值：保持不变（沿用 2013 冻结的 Real PIT As-of 中位数，重新由校准期计算，应一致）
- LOW_SAMPLE_WARN_MAX: 主模型 11；MIN=12 时不定义 warn 区间，保持 11 仅作参考标记

注意：MIN=12 时 LOW_SAMPLE_WARNING 区间改为 12~15（相对新门槛的 8~11 等价位置）。
但为忠实反映"n 在门槛附近"的估计稳定性，本脚本定义 warn = (n >= MIN) and (n <= MIN+3)。
所有输出文件使用 _Task5 后缀，不覆盖原 Real PIT 文件。
"""
from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
from pit_pipeline import PITStore

ASSETS = ['SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU']
REGIMES = ['Expansion', 'Overheating', 'Slowdown', 'Stagflation']

CALIB_START, CALIB_END = pd.Timestamp('2005-01-01'), pd.Timestamp('2012-12-01')
BT_START, BT_END = pd.Timestamp('2013-01-01'), pd.Timestamp('2025-12-01')

# ===== Task 5 变更参数 =====
EST_WINDOW = 90              # 主模型 60 → 90
MIN_REGIME_SAMPLES = 12      # 主模型 8 → 12
LOW_SAMPLE_WARN_MAX = MIN_REGIME_SAMPLES + 3   # n 在 [12,15] 标记 warn（参考）
RF_DIVISOR = 1200.0

store = PITStore()


# ---- 数据加载（与主模型一致） ----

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
    rf = rf.rename(columns={'monthly_risk_free_rate': 'rf'})
    return rf[['Month', 'rf']]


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


# ---- Real PIT As-of 信号生成（与主模型完全一致） ----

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
            val = row.value
            bv = base_row.value.iloc[0]
            yoy = val / bv - 1
            obs_month = obs.to_period('M')
            dec_month = D.to_period('M')
            signal_age = (dec_month - obs_month).n
            fs = snap[snap.obs_date == obs].first_seen_vintage_date.iloc[0]
            return {
                'obs_month': obs_month, 'obs_date': obs,
                'base_obs_date': base_obs, 'vintage_date': vintage,
                'value': val, 'base_value': bv, 'yoy': yoy,
                'signal_age_months': signal_age,
                'first_seen_vintage_date': fs,
                'carry_forward': False, 'asof_date': D,
            }
    return None


def build_real_pit_signals(start, end):
    rows = []
    last_g = None
    last_c = None
    last_g_meta = None
    last_c_meta = None
    for D in pd.date_range(start, end, freq='MS'):
        rec = {'decision_date': D}
        for sid, prefix in [('INDPRO', 'g'), ('CPIAUCSL', 'c')]:
            result = real_pit_signal(sid, D)
            if result is not None:
                if prefix == 'g':
                    last_g = result
                    last_g_meta = result
                else:
                    last_c = result
                    last_c_meta = result
                src = result
                cf = False
            else:
                src = last_g_meta if prefix == 'g' else last_c_meta
                cf = src is not None
                if src is None:
                    rec[f'{prefix}_yoy'] = np.nan
                    rec[f'{prefix}_obs_month'] = pd.NaT
                    rec[f'{prefix}_vintage_date'] = pd.NaT
                    rec[f'{prefix}_signal_age'] = np.nan
                    rec[f'{prefix}_first_seen'] = pd.NaT
                    rec[f'{prefix}_carry_forward'] = False
                    rec[f'{prefix}_valid'] = False
                    continue
            rec[f'{prefix}_yoy'] = src['yoy']
            rec[f'{prefix}_obs_month'] = src['obs_month'].to_timestamp()
            rec[f'{prefix}_obs_date'] = src['obs_date']
            rec[f'{prefix}_vintage_date'] = src['vintage_date']
            rec[f'{prefix}_signal_age'] = src['signal_age_months']
            rec[f'{prefix}_first_seen'] = src['first_seen_vintage_date']
            rec[f'{prefix}_carry_forward'] = cf
            rec[f'{prefix}_valid'] = True
            rec[f'{prefix}_index_value'] = src['value']
            rec[f'{prefix}_base_value'] = src['base_value']
            rec[f'{prefix}_base_obs_date'] = src['base_obs_date']
        rows.append(rec)
    return pd.DataFrame(rows)


def main():
    print('=' * 70)
    print('Task 5 — Scheme A 稳健性: EST_WINDOW=90, MIN_REGIME_SAMPLES=12')
    print('=' * 70)

    # Step 1-2: 校准期信号 + 固定阈值（应与主模型一致）
    print('\n[1] 生成 2005-01 ~ 2012-12 Real PIT As-of 校准信号...')
    cal_sig = build_real_pit_signals(CALIB_START, CALIB_END)
    g_valid = cal_sig['g_valid'].sum()
    c_valid = cal_sig['c_valid'].sum()
    print(f'  Growth: valid={g_valid} | Inflation: valid={c_valid}')

    print('\n[2] 计算固定阈值 (与主模型同一方法，应一致)...')
    g_med = cal_sig['g_yoy'].median()
    c_med = cal_sig['c_yoy'].median()
    print(f'  Growth Threshold = {g_med:.6f} (主模型 0.030587)')
    print(f'  Inflation Threshold = {c_med:.6f} (主模型 0.027382)')

    # Step 3-4: 回测期信号 + Regime（与主模型一致，仅阈值判定）
    print('\n[3] 生成 2013-01 ~ 2025-12 回测期信号...')
    bt_sig = build_real_pit_signals(BT_START, BT_END)
    bt_sig['regime'] = [classify(g, c, g_med, c_med)
                        for g, c in zip(bt_sig['g_yoy'], bt_sig['c_yoy'])]
    print(f'  Regime 分布: {bt_sig["regime"].value_counts().to_dict()}')

    # Step 5: 历史信号 2005-2012（用于 Rolling90，需更长历史）
    print('\n[5] 生成 2005-2012 历史信号 (Rolling90 需更长历史)...')
    hist_sig = build_real_pit_signals('2005-01-01', '2012-12-01')
    hist_sig['regime'] = [classify(g, c, g_med, c_med)
                          for g, c in zip(hist_sig['g_yoy'], hist_sig['c_yoy'])]

    # Step 6: 合并
    print('\n[6] 合并信号并计算下游 (EST_WINDOW=90)...')
    all_sig = pd.concat([hist_sig, bt_sig], ignore_index=True)
    etf = load_etf_panel()
    rf = load_rf()
    data = etf.merge(rf, on='Month', how='left').merge(
        all_sig[['decision_date', 'g_yoy', 'c_yoy', 'regime',
                 'g_obs_month', 'c_obs_month', 'g_vintage_date', 'c_vintage_date',
                 'g_first_seen', 'c_first_seen', 'g_signal_age', 'c_signal_age',
                 'g_carry_forward', 'c_carry_forward']],
        left_on='Month', right_on='decision_date', how='left')

    # Step 7: 逐月 Rolling90 Sharpe + 配置 (MIN=12)
    print(f'\n[7] 计算 2013-2025 Rolling{EST_WINDOW} Sharpe + 配置 (MIN={MIN_REGIME_SAMPLES})...')
    decisions = pd.date_range(BT_START, BT_END, freq='MS')
    alloc_rows, sharpe_rows, regime_out_rows = [], [], []

    for m in decisions:
        win_end = m - pd.DateOffset(months=1)
        win_start = m - pd.DateOffset(months=EST_WINDOW)
        w = data[(data['Month'] >= win_start) & (data['Month'] <= win_end)].copy()
        cur = data[data['Month'] == m]
        cur_regime = cur['regime'].iloc[0] if len(cur) else None
        cur_g = cur['g_yoy'].iloc[0] if len(cur) else np.nan
        cur_c = cur['c_yoy'].iloc[0] if len(cur) else np.nan
        g_obs = cur['g_obs_month'].iloc[0] if len(cur) else pd.NaT
        c_obs = cur['c_obs_month'].iloc[0] if len(cur) else pd.NaT
        g_vint = cur['g_vintage_date'].iloc[0] if len(cur) else pd.NaT
        c_vint = cur['c_vintage_date'].iloc[0] if len(cur) else pd.NaT
        g_fs = cur['g_first_seen'].iloc[0] if len(cur) else pd.NaT
        c_fs = cur['c_first_seen'].iloc[0] if len(cur) else pd.NaT
        g_age = cur['g_signal_age'].iloc[0] if len(cur) else np.nan
        c_age = cur['c_signal_age'].iloc[0] if len(cur) else np.nan
        g_cf = cur['g_carry_forward'].iloc[0] if len(cur) else False
        c_cf = cur['c_carry_forward'].iloc[0] if len(cur) else False

        sub = w[w['regime'] == cur_regime] if cur_regime else w.iloc[0:0]
        n_cur = len(sub)
        insufficient = (n_cur < MIN_REGIME_SAMPLES) or (cur_regime is None)
        low_sample_warn = (MIN_REGIME_SAMPLES <= n_cur <= LOW_SAMPLE_WARN_MAX)

        reg_sharpe = {}
        for a in ASSETS:
            sh = sharpe_ratio(sub[a] - sub['rf']) if n_cur >= 1 else np.nan
            formal = sh if n_cur >= MIN_REGIME_SAMPLES else np.nan
            reg_sharpe[a] = sh
            sharpe_rows.append({
                'decision': m, 'regime': cur_regime, 'n_samples': n_cur,
                'insufficient': insufficient, 'low_sample_warning': low_sample_warn,
                'asset': a, 'formal_sharpe': formal,
                'raw_sharpe': sh, 'is_formal': n_cur >= MIN_REGIME_SAMPLES,
            })

        regime_out_rows.append({
            'Month': m, 'g_signal': cur_g, 'c_signal': cur_c,
            'g_obs_month': g_obs, 'c_obs_month': c_obs,
            'g_vintage': g_vint, 'c_vintage': c_vint,
            'g_first_seen': g_fs, 'c_first_seen': c_fs,
            'g_signal_age': g_age, 'c_signal_age': c_age,
            'g_carry_forward': g_cf, 'c_carry_forward': c_cf,
            'regime': cur_regime,
            'g_threshold': g_med, 'i_threshold': c_med,
        })

        if insufficient:
            alloc_rows.append({
                'decision_month': m,
                'growth_obs_month': g_obs, 'inflation_obs_month': c_obs,
                'growth_release_date': g_fs, 'inflation_release_date': c_fs,
                'growth_vintage': g_vint, 'inflation_vintage': c_vint,
                'growth_yoy': cur_g, 'inflation_yoy': cur_c,
                'current_regime': cur_regime,
                'regime_sample_count': n_cur,
                'low_sample_warning': low_sample_warn,
                'insufficient': True,
                'asset1': 'RISK_FREE', 'asset2': 'RISK_FREE',
                'asset1_weight': 1.0, 'asset2_weight': 0.0,
                'risk_free_allocation_flag': True,
                'next_month_return': rf[rf['Month'] == m]['rf'].iloc[0]
                                     if len(rf[rf['Month'] == m]) else np.nan,
            })
        else:
            ranked = sorted(reg_sharpe.items(),
                            key=lambda x: (x[1] if not np.isnan(x[1]) else -1e9),
                            reverse=True)
            a1, a2 = ranked[0][0], ranked[1][0]
            next_ret = (cur[a1].iloc[0] * 0.5 + cur[a2].iloc[0] * 0.5) if len(cur) else np.nan
            alloc_rows.append({
                'decision_month': m,
                'growth_obs_month': g_obs, 'inflation_obs_month': c_obs,
                'growth_release_date': g_fs, 'inflation_release_date': c_fs,
                'growth_vintage': g_vint, 'inflation_vintage': c_vint,
                'growth_yoy': cur_g, 'inflation_yoy': cur_c,
                'current_regime': cur_regime,
                'regime_sample_count': n_cur,
                'low_sample_warning': low_sample_warn,
                'insufficient': False,
                'asset1': a1, 'asset2': a2,
                'asset1_weight': 0.5, 'asset2_weight': 0.5,
                'risk_free_allocation_flag': False,
                'next_month_return': next_ret,
                'rank1_sharpe': ranked[0][1], 'rank2_sharpe': ranked[1][1],
            })

    regime_df = pd.DataFrame(regime_out_rows)
    sharpe_df = pd.DataFrame(sharpe_rows)
    alloc_df = pd.DataFrame(alloc_rows)

    # Step 8: 输出（全部 _Task5 后缀）
    print('\n[8] 保存 Task5 输出...')
    out = PROJECT_ROOT
    regime_df.to_csv(out / 'Scheme_A_Task5_Regime_Classification.csv',
                     index=False, encoding='utf-8-sig')
    sharpe_df.to_csv(out / 'Scheme_A_Task5_Final_Sharpe.csv',
                     index=False, encoding='utf-8-sig')
    alloc_df.to_csv(out / 'Scheme_A_Task5_Monthly_Allocation.csv',
                    index=False, encoding='utf-8-sig')

    thr_df = pd.DataFrame([{
        'Threshold': 'Growth', 'Value': g_med,
        'Method': 'Median(Real PIT As-of Growth YoY, 2005-01~2012-12) — same as main model',
        'Valid_Samples': int(g_valid), 'Total_Months': 96,
        'Frozen_At': '2013-01-01',
    }, {
        'Threshold': 'Inflation', 'Value': c_med,
        'Method': 'Median(Real PIT As-of Inflation YoY, 2005-01~2012-12) — same as main model',
        'Valid_Samples': int(c_valid), 'Total_Months': 96,
        'Frozen_At': '2013-01-01',
    }])
    thr_df.to_csv(out / 'Scheme_A_Task5_Thresholds.csv', index=False, encoding='utf-8-sig')

    # Top2 频率
    normal = alloc_df[~alloc_df['insufficient']]
    freq_rows = []
    for reg in REGIMES:
        sub = normal[normal['current_regime'] == reg]
        n_months = len(sub)
        if n_months == 0:
            continue
        for a in ASSETS:
            n_top2 = ((sub['asset1'] == a) | (sub['asset2'] == a)).sum()
            freq_rows.append({
                'regime': reg, 'normal_months': n_months,
                'total_slots': 2 * n_months, 'asset': a,
                'top2_count': n_top2,
                'frequency': n_top2 / (2 * n_months) if n_months else 0,
            })
    pd.DataFrame(freq_rows).to_csv(out / 'Scheme_A_Task5_Top2_Frequency.csv',
                                   index=False, encoding='utf-8-sig')

    # 统计汇总
    print('\n' + '=' * 70)
    print('Task 5 统计汇总 (EST=90, MIN=12)')
    print('=' * 70)
    print(f'Growth Threshold: {g_med:.6f} | Inflation Threshold: {c_med:.6f}')
    print(f'校准有效样本: Growth {int(g_valid)}/96, Inflation {int(c_valid)}/96')
    print(f'回测月数: {len(alloc_df)}')
    print(f'正常配置月: {int((~alloc_df["insufficient"]).sum())}')
    print(f'无风险月: {int(alloc_df["insufficient"].sum())}')
    print(f'LOW_SAMPLE_WARNING 月: {int(alloc_df["low_sample_warning"].sum())}')
    print(f'\nRegime 分布: {alloc_df["current_regime"].value_counts().to_dict()}')
    print(f'\n不足月 Regime: {alloc_df[alloc_df["insufficient"]]["current_regime"].value_counts().to_dict()}')
    print(f'\n样本量分布(n=正常月): min={normal["regime_sample_count"].min()} '
          f'max={normal["regime_sample_count"].max()} mean={normal["regime_sample_count"].mean():.1f}')


if __name__ == '__main__':
    main()
