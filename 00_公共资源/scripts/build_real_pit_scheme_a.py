# -*- coding: utf-8 -*-
"""Scheme A — Real PIT As-of + Actual Release Date 方法论重建。

核心变化（相对旧 t-2 版本）：
1. 取消固定 obs=decision-2 映射；改为每个决策日 D 用 vintage≤D 的最新可用 obs。
2. 校准期每月使用其自身决策日的 PIT vintage（非单一 2012-12-31 快照）。
3. MIN_REGIME_SAMPLES 从 12 改为 8；n=8~11 标记 LOW_SAMPLE_WARNING。
4. 无新数据发布时沿用上一次已公布信号（不制造 NaN）。

所有原始 ETF/rf/资产逻辑保持不变。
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
SERIES = {'Growth': 'INDPRO', 'Inflation': 'CPIAUCSL'}

CALIB_START, CALIB_END = pd.Timestamp('2005-01-01'), pd.Timestamp('2012-12-01')
BT_START, BT_END = pd.Timestamp('2013-01-01'), pd.Timestamp('2025-12-01')
EST_WINDOW = 60
MIN_REGIME_SAMPLES = 8
LOW_SAMPLE_WARN_MAX = 11
RF_DIVISOR = 1200.0

store = PITStore()

# ---- 数据加载（与旧脚本一致，不改） ----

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

# ---- Real PIT As-of 信号生成（核心新逻辑） ----

def real_pit_signal(sid, D):
    """对决策日 D（月初第1天），用 PITStore 找：
    1. vintage_date <= D 的最新 vintage
    2. 该 vintage 内 value 非空的最新 obs_date
    3. 用同一 vintage 内 obs_date 和 obs_date-12月 计算单 vintage YoY
    
    返回 dict: obs_month, vintage, yoy, value, base_value, base_obs,
              signal_age_months, release_proxy(first_seen), carry_forward(bool)
    """
    D = pd.Timestamp(D).normalize()
    vs = store.df[(store.df.series_id == sid) & (store.df.vintage_date <= D)]
    if vs.empty:
        return None
    vintage = vs.vintage_date.max()
    snap = vs[vs.vintage_date == vintage].copy()
    # 找该 vintage 内 value 非空的最新 obs_date
    valid = snap[snap.value.notna()].sort_values('obs_date')
    if valid.empty:
        return None
    
    # 逐个尝试从最新往回找有有效 YoY 的 obs（处理基期缺失情况）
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
            
            # first_seen as conservative release proxy
            fs = snap[snap.obs_date == obs].first_seen_vintage_date.iloc[0]
            
            return {
                'obs_month': obs_month,
                'obs_date': obs,
                'base_obs_date': base_obs,
                'vintage_date': vintage,
                'value': val,
                'base_value': bv,
                'yoy': yoy,
                'signal_age_months': signal_age,
                'first_seen_vintage_date': fs,
                'carry_forward': False,
                'asof_date': D,
            }
    
    # 该 vintage 内无任何有效 YoY（全部缺基期）→ 返回 None，调用者负责 carry forward
    return None


def build_real_pit_signals(start, end):
    """为 start~end 每个决策月生成 Real PIT As-of 信号。
    
    规则：
    - 决策日 D = 每月1号（保守假设，无 intraday 发布时间信息）
    - 每个 sid 独立查找最新可得 obs
    - 无新发布 → carry forward 上一次信号（记录 carry_forward=True）
    - 确实无有效 YoY → NaN（仅在首次且无任何基期时）
    """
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
                # carry forward
                src = last_g_meta if prefix == 'g' else last_c_meta
                cf = src is not None
                if src is None:
                    # 首次就无数据，标记 NaN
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
    print('Scheme A — Real PIT As-of + Actual Release Date')
    print('=' * 70)
    
    # ===== Step 1: 校准期信号 (2005-01 ~ 2012-12) =====
    print('\n[1] 生成 2005-01 ~ 2012-12 Real PIT As-of 校准信号...')
    cal_sig = build_real_pit_signals(CALIB_START, CALIB_END)
    print(f'  rows={len(cal_sig)}')
    g_valid = cal_sig['g_valid'].sum()
    c_valid = cal_sig['c_valid'].sum()
    g_nan = cal_sig['g_yoy'].isna().sum()
    c_nan = cal_sig['c_yoy'].isna().sum()
    print(f'  Growth: valid={g_valid} NaN={g_nan}')
    print(f'  Inflation: valid={c_valid} NaN={c_nan}')
    
    # ===== Step 2: 计算固定阈值 =====
    print('\n[2] 计算 Real PIT As-of 固定阈值...')
    g_med = cal_sig['g_yoy'].median()
    c_med = cal_sig['c_yoy'].median()
    print(f'  Growth Threshold = {g_med:.6f}')
    print(f'  Inflation Threshold = {c_med:.6f}')
    print(f'  (有效样本: Growth {int(g_valid)}/96, Inflation {int(c_valid)}/96)')
    
    # ===== Step 3: 2013-2025 回测期信号 =====
    print('\n[3] 生成 2013-01 ~ 2025-12 Real PIT As-of 回测期信号...')
    bt_sig = build_real_pit_signals(BT_START, BT_END)
    print(f'  rows={len(bt_sig)}')
    
    # ===== Step 4: 2013-2025 Regime 分类 =====
    print('\n[4] 分类 2013-2025 Regime...')
    bt_sig['regime'] = [classify(g, c, g_med, c_med)
                        for g, c in zip(bt_sig['g_yoy'], bt_sig['c_yoy'])]
    regime_counts = bt_sig['regime'].value_counts().to_dict()
    print(f'  Regime 分布: {regime_counts}')
    none_months = bt_sig[bt_sig['regime'].isna()]['decision_date']
    if len(none_months):
        print(f'  Regime=None 月份: {none_months.dt.strftime("%Y-%m").tolist()}')
    
    # ===== Step 5: 历史信号 (2005-2012) 用于 Rolling60 =====
    print('\n[5] 生成 2005-2012 历史信号用于 Rolling60...')
    hist_sig = build_real_pit_signals('2005-01-01', '2012-12-01')
    hist_sig['regime'] = [classify(g, c, g_med, c_med)
                          for g, c in zip(hist_sig['g_yoy'], hist_sig['c_yoy'])]
    print(f'  rows={len(hist_sig)}')
    print(f'  历史 Regime: {hist_sig["regime"].value_counts().to_dict()}')
    
    # ===== Step 6: 合并所有信号用于 Rolling60 =====
    print('\n[6] 合并信号并计算下游...')
    all_sig = pd.concat([hist_sig, bt_sig], ignore_index=True)
    etf = load_etf_panel()
    rf = load_rf()
    data = etf.merge(rf, on='Month', how='left').merge(
        all_sig[['decision_date', 'g_yoy', 'c_yoy', 'regime',
                 'g_obs_month', 'c_obs_month', 'g_vintage_date', 'c_vintage_date',
                 'g_first_seen', 'c_first_seen', 'g_signal_age', 'c_signal_age',
                 'g_carry_forward', 'c_carry_forward']],
        left_on='Month', right_on='decision_date', how='left')
    
    # ===== Step 7: 逐月计算 Rolling60 Sharpe + 配置 =====
    print('\n[7] 计算 2013-2025 Rolling60 Sharpe + 配置 (MIN=8)...')
    decisions = pd.date_range(BT_START, BT_END, freq='MS')
    alloc_rows, sharpe_rows, regime_out_rows = [], [], []
    
    for m in decisions:
        win_end = m - pd.DateOffset(months=1)
        win_start = m - pd.DateOffset(months=EST_WINDOW)
        w = data[(data['Month'] >= win_start) & (data['Month'] <= win_end)].copy()
        # 历史窗口 Regime：用历史月自身的 regime（已在 all_sig 中按各自决策日生成）
        # 即 w['regime'] = 该历史月作为决策月的 regime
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
    
    # ===== 输出 =====
    print('\n[8] 保存输出...')
    out = PROJECT_ROOT
    
    # 1. 校准信号
    cal_out = cal_sig[['decision_date', 'g_obs_month', 'g_vintage_date',
                       'g_first_seen', 'g_yoy', 'g_signal_age', 'g_carry_forward',
                       'g_index_value', 'g_base_value',
                       'c_obs_month', 'c_vintage_date', 'c_first_seen',
                       'c_yoy', 'c_signal_age', 'c_carry_forward',
                       'c_index_value', 'c_base_value']].copy()
    cal_out.columns = ['Decision_Date', 'Growth_Obs_Month', 'Growth_Vintage',
                       'Growth_First_Seen', 'Growth_YoY', 'Growth_Signal_Age',
                       'Growth_Carry_Forward', 'Growth_Index', 'Growth_Base_Index',
                       'Inflation_Obs_Month', 'Inflation_Vintage',
                       'Inflation_First_Seen', 'Inflation_YoY', 'Inflation_Signal_Age',
                       'Inflation_Carry_Forward', 'Inflation_Index', 'Inflation_Base_Index']
    cal_out.to_csv(out / 'Scheme_A_Real_PIT_Calibration.csv', index=False, encoding='utf-8-sig')
    
    # 2. 阈值
    thr_df = pd.DataFrame([{
        'Threshold': 'Growth', 'Value': g_med,
        'Method': 'Median(Real PIT As-of Growth YoY, 2005-01~2012-12)',
        'Valid_Samples': int(g_valid), 'Total_Months': 96,
        'As-of_Date': '2012-12-01 (last calibration decision)',
        'Frozen_At': '2013-01-01 (first investment decision)',
    }, {
        'Threshold': 'Inflation', 'Value': c_med,
        'Method': 'Median(Real PIT As-of Inflation YoY, 2005-01~2012-12)',
        'Valid_Samples': int(c_valid), 'Total_Months': 96,
        'As-of_Date': '2012-12-01 (last calibration decision)',
        'Frozen_At': '2013-01-01 (first investment decision)',
    }])
    thr_df.to_csv(out / 'Scheme_A_Real_PIT_Thresholds.csv', index=False, encoding='utf-8-sig')
    
    # 3. Release Date Audit
    audit_rows = []
    for _, r in regime_df.iterrows():
        for sid_name, prefix in [('INDPRO', 'g'), ('CPIAUCSL', 'c')]:
            audit_rows.append({
                'Decision_Date': r['Month'],
                'Series_ID': sid_name,
                'Observation_Month': r[f'{prefix}_obs_month'],
                'Vintage_Date': r[f'{prefix}_vintage'],
                'First_Seen_Date': r[f'{prefix}_first_seen'],
                'As-of_Date': r['Month'],
                'Signal_Age_Months': r[f'{prefix}_signal_age'],
                'YoY': r[f'{prefix}_signal'] if prefix == 'g' else r[f'{prefix}_signal'],
                'Carry_Forward': r[f'{prefix}_carry_forward'],
                'Release_Date_Source': 'first_seen_vintage_date (proxy; official release_date unavailable)',
            })
    pd.DataFrame(audit_rows).to_csv(out / 'Scheme_A_Real_PIT_Release_Date_Audit.csv',
                                     index=False, encoding='utf-8-sig')
    
    # 4. Regime Classification
    regime_df.to_csv(out / 'Scheme_A_Real_PIT_Regime_Classification.csv',
                     index=False, encoding='utf-8-sig')
    
    # 5. Historical Regime (2005-2025)
    hist_out = pd.concat([
        hist_sig.assign(period='calibration'),
        bt_sig.assign(period='backtest'),
    ], ignore_index=True)
    hist_out.to_csv(out / 'Scheme_A_Real_PIT_Historical_Regime.csv',
                    index=False, encoding='utf-8-sig')
    
    # 6. Final Sharpe
    sharpe_df.to_csv(out / 'Scheme_A_Real_PIT_Final_Sharpe.csv',
                     index=False, encoding='utf-8-sig')
    
    # 7. Monthly Allocation
    alloc_df.to_csv(out / 'Scheme_A_Real_PIT_Monthly_Allocation.csv',
                    index=False, encoding='utf-8-sig')
    
    # 8. Top2 Frequency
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
    freq_df = pd.DataFrame(freq_rows)
    freq_df.to_csv(out / 'Scheme_A_Real_PIT_Top2_Frequency.csv',
                   index=False, encoding='utf-8-sig')
    
    # ===== 统计汇总 =====
    print('\n' + '=' * 70)
    print('统计汇总')
    print('=' * 70)
    print(f'Growth Threshold (Real PIT): {g_med:.6f}')
    print(f'Inflation Threshold (Real PIT): {c_med:.6f}')
    print(f'校准有效样本: Growth {int(g_valid)}/96, Inflation {int(c_valid)}/96')
    print(f'回测月数: {len(alloc_df)}')
    print(f'正常配置月: {int((~alloc_df["insufficient"]).sum())}')
    print(f'无风险月: {int(alloc_df["insufficient"].sum())}')
    print(f'LOW_SAMPLE_WARNING 月: {int(alloc_df["low_sample_warning"].sum())}')
    print(f'\nRegime 分布: {alloc_df["current_regime"].value_counts().to_dict()}')
    print(f'\n不足月 Regime: {alloc_df[alloc_df["insufficient"]]["current_regime"].value_counts().to_dict()}')
    
    # 检查 carry forward
    cf_months = bt_sig[bt_sig['g_carry_forward'] | bt_sig['c_carry_forward']]
    if len(cf_months):
        print(f'\nCarry forward 月份: {cf_months["decision_date"].dt.strftime("%Y-%m").tolist()}')
    
    # 2025 末尾特殊检查
    print('\n2025 末尾信号检查:')
    for _, r in bt_sig[bt_sig['decision_date'] >= '2025-09-01'].iterrows():
        print(f'  D={r["decision_date"].strftime("%Y-%m-%d")} '
              f'g_obs={r["g_obs_month"]} age={r["g_signal_age"]}m '
              f'c_obs={r["c_obs_month"]} age={r["c_signal_age"]}m '
              f'regime={r["regime"]}')
    
    print('\n[完成] 所有输出已保存')


if __name__ == '__main__':
    main()
