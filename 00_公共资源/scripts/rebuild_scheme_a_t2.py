# -*- coding: utf-8 -*-
"""Scheme A 同口径(t-2) PIT 阈值完整重建。

修正：正式 PIT 阈值改为"严格同口径"——对每个校准决策月 d 用 obs=d-2 宏观 YoY，
统一取 as-of=2012-12-31 的信息集，中位数。与旧 PIT 阈值(0.025283/0.026928，
直接对原始YoY中位数，口径不一致)不同。

结果：Growth=0.025514, Inflation=0.027013 (94/96有效, 2005-01/02缺失因PIT无2003基期)。
使用新阈值重算 2013-2025 全部下游。

不修改：96月校准期、Rolling60、MIN_REGIME_SAMPLES=12、资产池、无风险配置规则。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
from pit_pipeline import PITStore  # noqa: E402
import rebuild_scheme_a_pit as R  # noqa: E402

store = PITStore()
CAL_DECISIONS = pd.date_range('2005-01-01', '2012-12-01', freq='MS')


def t2_median(sid: str, asof: pd.Timestamp):
    """同口径 t-2：每个校准决策月 d 用 obs=d-2 的 YoY（同一 vintage）。"""
    snap = store.get_snapshot(sid, asof)
    vintage = snap['vintage_date'].max()
    s = snap.set_index('obs_date')['value'].sort_index()
    rows = []
    for dm in CAL_DECISIONS:
        obs = dm - pd.DateOffset(months=2)
        base = obs - pd.DateOffset(months=12)
        val = s.get(obs, np.nan)
        bv = s.get(base, np.nan)
        yoy = val / bv - 1 if (pd.notna(val) and pd.notna(bv)) else np.nan
        rows.append({'decision': dm, 'obs_month': obs, 'base_month': base,
                     'value': val, 'base_value': bv, 'yoy': yoy})
    df = pd.DataFrame(rows)
    valid = df[df['yoy'].notna()]
    return vintage, df, valid


def main():
    # 同口径阈值 A(Latest) / B(PIT)
    va, da, va_ok = t2_median('INDPRO', '2026-11-12')
    vc, dc, vc_ok = t2_median('CPIAUCSL', '2026-11-12')
    vb, db, vb_ok = t2_median('INDPRO', '2012-12-31')
    vd, dd, vd_ok = t2_median('CPIAUCSL', '2012-12-31')

    gth_latest = va_ok['yoy'].median()
    ith_latest = vc_ok['yoy'].median()
    gth_pit = vb_ok['yoy'].median()
    ith_pit = vd_ok['yoy'].median()

    print('==== 严格同口径(t-2) 阈值 ====')
    print(f'校准决策月: {CAL_DECISIONS.min().date()} ~ {CAL_DECISIONS.max().date()} (96个)')
    print(f'每个决策月 d 用 obs=d-2 宏观 YoY, 同一 vintage')
    print()
    print('A(Latest Vintage + t-2, 96决策月):')
    print(f'  Growth={gth_latest:.6f} n={len(va_ok)}/96')
    print(f'  Inflation={ith_latest:.6f} n={len(vc_ok)}/96')
    print('B(PIT Vintage 2012-12-31 + t-2, 96决策月):')
    print(f'  Growth={gth_pit:.6f} n={len(vb_ok)}/96')
    print(f'  Inflation={ith_pit:.6f} n={len(vd_ok)}/96')
    print()
    print('B 缺失决策月 (2005-01/02 因 PIT vintage 无 2003 基期):')
    for _, r in db[db['yoy'].isna()].iterrows():
        print(f'  决策{r["decision"].strftime("%Y-%m")} obs={r["obs_month"].strftime("%Y-%m")} '
              f'基期={r["base_month"].strftime("%Y-%m")}')
    for _, r in dd[dd['yoy'].isna()].iterrows():
        print(f'  决策{r["decision"].strftime("%Y-%m")} obs={r["obs_month"].strftime("%Y-%m")} '
              f'基期={r["base_month"].strftime("%Y-%m")}')
    print()

    # 用新 PIT 同口径阈值重算下游
    print('==== 下游重算 (新同口径 PIT 阈值) ====')
    regime_df, sharpe_df, alloc_df, fb_freq = R.compute_downstream(store, gth_pit, ith_pit)
    print(f'决策月 {len(alloc_df)} | 不足月 {int(alloc_df.insufficient.sum())} '
          f'| 正常月 {int((~alloc_df.insufficient).sum())}')
    print('Regime 分布:', alloc_df['curr_regime'].value_counts().to_dict())
    print('不足月 Regime:', alloc_df[alloc_df.insufficient]['curr_regime'].value_counts().to_dict())
    print()

    # 输出新的正式文件
    regime_df.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Regime_Classification.csv',
                     index=False, encoding='utf-8-sig')
    sharpe_df.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Final_Sharpe.csv',
                     index=False, encoding='utf-8-sig')
    alloc_df.to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Monthly_Allocation.csv',
                    index=False, encoding='utf-8-sig')
    print('已输出: Scheme_A_PIT_Regime_Classification.csv / Final_Sharpe.csv / Monthly_Allocation.csv')

    # 保存同口径阈值对比
    cmp_rows = [
        {'口径': 'A(Latest+t-2)', 'Growth': gth_latest, 'Inflation': ith_latest,
         'Growth_n': len(va_ok), 'Inflation_n': len(vc_ok), 'vintage': '2026-11-12'},
        {'口径': 'B(PIT+t-2)', 'Growth': gth_pit, 'Inflation': ith_pit,
         'Growth_n': len(vb_ok), 'Inflation_n': len(vd_ok), 'vintage': '2012-12-31'},
    ]
    pd.DataFrame(cmp_rows).to_csv(PROJECT_ROOT / 'Scheme_A_PIT_Threshold_T2_SameSample.csv',
                                  index=False, encoding='utf-8-sig')
    print('\n已输出: Scheme_A_PIT_Threshold_T2_SameSample.csv')


if __name__ == '__main__':
    main()
