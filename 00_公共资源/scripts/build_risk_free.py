# -*- coding: utf-8 -*-
"""构建月度无风险利率（基于原 Excel 的 1M Treasury Yield）并生成 Task 3 方法论文档。

本次不运行最终投资组合回测，也不修改原始 Excel。
只读原 Excel Monthly Panel，输出：
  - Monthly_Risk_Free_Rate.csv
  - Regime_Sample_Counts.csv（支撑数据，方法论文档引用）
  - Risk_Free_Rate_Audit.md
  - Task3_Sharpe_Methodology.md
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
ORIGINAL = PROJECT_ROOT / 'Investments_数据集.xlsx'

ASSET_COLS = ['SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU']

# ---- 方法论参数（均为"待商定假设"，可配置） ----
CALIB_START, CALIB_END = pd.Timestamp('2005-01-01'), pd.Timestamp('2012-12-01')
BT_START, BT_END = pd.Timestamp('2013-01-01'), pd.Timestamp('2025-12-01')
EST_WINDOW = 60          # 资产表现估计窗口（月），正式采用 Rolling 60 Months（方案 A）
ROLL_THRESH_WINDOW = 48  # 方案B 滚动阈值窗口（月）
MIN_REGIME_SAMPLES = 12  # 某 Regime 样本数低于此值标记为不足
RF_DIVISOR = 1200.0      # 年化百分比 -> 月度小数收益率


def load_panel() -> pd.DataFrame:
    """只读原 Excel Monthly Panel，返回标准化列名。"""
    raw = pd.read_excel(ORIGINAL, sheet_name='Monthly Panel', header=2)
    cols = {raw.columns[i]: c for i, c in enumerate([
        'Month', 'SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU',
        'g_yoy', 'c_yoy', 'yld', 'rf', 'gsig', 'csig'])}
    d = raw.rename(columns=cols)[list(cols.values())].copy()
    d['Month'] = pd.to_datetime(d['Month']).dt.tz_localize(None)
    return d


def build_monthly_rf(d: pd.DataFrame) -> pd.DataFrame:
    """构建月度无风险利率：Rf_monthly = Annualized_Yield_Percent / 1200。"""
    out = pd.DataFrame({
        'Month': d['Month'],
        'annual_yield_pct': d['yld'].astype(float),
        'monthly_risk_free_rate': d['yld'].astype(float) / RF_DIVISOR,
    })
    out['source'] = ('FRED DGS1MO (1-Month Treasury Constant Maturity Rate, monthly average); '
                     '原 Excel Source 标注: db.nomics FED/H15/RIFLGFCM01_N.M')
    out['conversion_formula'] = 'Rf_monthly = Annualized_Yield_Percent / 1200'
    out['note'] = ('基于 1M Treasury Yield 的月度近似无风险收益率，非精确的国债持有期总收益；'
                   '年化百分比收益率按月复利近似折算为月度小数收益率')
    return out


# ---- 时间可得性（as-of）逻辑 ----
def asof_available_rf_month(asof: pd.Timestamp) -> pd.Timestamp:
    """决策日 asof（所在月 m 内任意一天）时可得的最近完整月度无风险利率所属月份。

    DGS1MO 为日度、下一工作日更新；某月的月度均值须待该月结束后才完整。
    故决策日 m 月（无论月初还是月末）时，m 月均值尚未完整，可得的最近完整月为 m-1。
    这是保守规则，不依赖精确历史发布时刻，不会提前使用未公布数据。
    """
    m_start = asof.normalize().replace(day=1)
    return m_start - pd.DateOffset(months=1)


def asof_query(d: pd.DataFrame, asof: pd.Timestamp) -> dict:
    """返回决策日 asof 可得的月度无风险利率。"""
    rf = build_monthly_rf(d).set_index('Month')
    avail_m = asof_available_rf_month(asof)
    row = rf.loc[rf.index == avail_m]
    if row.empty:
        return {'asof': asof, 'available_month': avail_m, 'annual_yield_pct': np.nan,
                'monthly_risk_free_rate': np.nan, 'status': 'no_complete_month_available'}
    r = row.iloc[0]
    return {'asof': asof, 'available_month': avail_m, 'annual_yield_pct': r['annual_yield_pct'],
            'monthly_risk_free_rate': r['monthly_risk_free_rate'], 'status': 'ok'}


# ---- Regime 分类 ----
def classify(growth: float, inflation: float, gth: float, ith: float) -> str | None:
    """四 Regime：以增长/通胀相对于阈值为高/低。"""
    if pd.isna(growth) or pd.isna(inflation):
        return None
    high_g, high_i = growth >= gth, inflation >= ith
    if high_g and not high_i:
        return 'Expansion'
    if high_g and high_i:
        return 'Overheating'
    if not high_g and not high_i:
        return 'Slowdown'
    return 'Stagflation'


def thresholds_a(d: pd.DataFrame) -> tuple[float, float]:
    """方案A：2005-2012 校准期 PIT 数据确定固定阈值（过去-only 中位数）。"""
    cal = d[(d['Month'] >= CALIB_START) & (d['Month'] <= CALIB_END)]
    return cal['gsig'].median(), cal['csig'].median()


def thresholds_b(d: pd.DataFrame, month: pd.Timestamp) -> tuple[float, float]:
    """方案B：过去 ROLL_THRESH_WINDOW 个月的中位数（过去-only，不含当月）。"""
    win = d[(d['Month'] >= month - pd.DateOffset(months=ROLL_THRESH_WINDOW)) & (d['Month'] < month)]
    if len(win) < 12:
        return np.nan, np.nan
    return win['gsig'].median(), win['csig'].median()


def regime_series(d: pd.DataFrame, scheme: str) -> pd.DataFrame:
    """按方案给每个月份打上 Regime 标签。

    返回列：Month, g_threshold, i_threshold, regime, threshold_rule。
    """
    rows = []
    if scheme == 'A':
        gth, ith = thresholds_a(d)
        for _, r in d.iterrows():
            rows.append({'Month': r['Month'], 'g_threshold': gth, 'i_threshold': ith,
                         'regime': classify(r['gsig'], r['csig'], gth, ith),
                         'threshold_rule': 'A: fixed 2005-2012 calibration median'})
    else:
        for _, r in d.iterrows():
            gth, ith = thresholds_b(d, r['Month'])
            rows.append({'Month': r['Month'], 'g_threshold': gth, 'i_threshold': ith,
                         'regime': classify(r['gsig'], r['csig'], gth, ith)
                         if not (pd.isna(gth) or pd.isna(ith)) else None,
                         'threshold_rule': 'B: rolling 48-month median (past-only)'})
    return pd.DataFrame(rows)


def regime_sample_counts(d: pd.DataFrame, scheme: str) -> pd.DataFrame:
    """每个决策月（回测期），统计过去 EST_WINDOW 个月各 Regime 的样本数。

    方案A：固定阈值，用于分类过去窗口内每个月。
    方案B：用当月滚动阈值，重新分类过去窗口内每个月。
    返回：Month, 各 Regime 样本数, 是否不足标记, 阈值。
    """
    reg = regime_series(d, scheme)
    d = d.merge(reg[['Month', 'g_threshold', 'i_threshold', 'regime']], on='Month', how='left')
    out = []
    for m in pd.date_range(BT_START, BT_END, freq='MS'):
        win = d[(d['Month'] >= m - pd.DateOffset(months=EST_WINDOW)) & (d['Month'] < m)]
        if scheme == 'B':
            gth, ith = thresholds_b(d, m)
            win = win.assign(regime=[classify(r['gsig'], r['csig'], gth, ith)
                                     for _, r in win.iterrows()] if not (pd.isna(gth) or pd.isna(ith))
                                else [None] * len(win))
        else:
            gth = win['g_threshold'].dropna()
            ith = win['i_threshold'].dropna()
            gth = gth.iloc[0] if len(gth) else np.nan
            ith = ith.iloc[0] if len(ith) else np.nan
        counts = {k: int((win['regime'] == k).sum()) for k in
                  ['Expansion', 'Overheating', 'Slowdown', 'Stagflation']}
        total = sum(counts.values())
        insufficient = {k: (v < MIN_REGIME_SAMPLES) for k, v in counts.items()}
        row = {'Month': m, 'scheme': scheme, 'g_threshold': gth, 'i_threshold': ith,
               'window_months': EST_WINDOW, 'total_classified': total}
        for k, v in counts.items():
            row[f'{k}_samples'] = v
            row[f'{k}_insufficient'] = insufficient[k]
        out.append(row)
    return pd.DataFrame(out)


def main():
    d = load_panel()
    # ---- 核对 ----
    assert len(d) == 252, f'expect 252 months, got {len(d)}'
    assert d['Month'].is_monotonic_increasing
    assert not d['Month'].duplicated().any()
    assert d['yld'].notna().all(), 'yld must have no missing'
    assert (d['yld'] >= 0).all() and (d['yld'] < 100).all(), 'yld looks out of percent range'
    # 与原 Excel 自带 Monthly RF approx. 核对
    assert np.allclose(d['rf'], d['yld'] / RF_DIVISOR, atol=1e-12), 'Excel RF col mismatch'
    print(f'核对通过: {len(d)} months, yld range [{d.yld.min()}, {d.yld.max()}], '
          f'rf==yld/1200 allclose, no dup/missing')

    # ---- 输出 1: Monthly_Risk_Free_Rate.csv ----
    rf = build_monthly_rf(d)
    rf_path = PROJECT_ROOT / 'Monthly_Risk_Free_Rate.csv'
    rf.to_csv(rf_path, index=False, encoding='utf-8-sig')
    print('Saved', rf_path, 'rows=', len(rf))

    # ---- as-of 查询测试 ----
    asof_tests = [pd.Timestamp('2013-01-31'), pd.Timestamp('2020-04-30'),
                  pd.Timestamp('2025-12-31')]
    print('\nAs-of query tests:')
    for a in asof_tests:
        print(' ', asof_query(d, a))

    # ---- 输出 2: Regime 样本数（两种方案） ----
    counts = pd.concat([regime_sample_counts(d, 'A'), regime_sample_counts(d, 'B')],
                       ignore_index=True)
    counts_path = PROJECT_ROOT / 'Regime_Sample_Counts.csv'
    counts.to_csv(counts_path, index=False, encoding='utf-8-sig')
    print('Saved', counts_path, 'rows=', len(counts))

    # ---- 输出 3: Risk_Free_Rate_Audit.md ----
    audit = f"""# Risk Free Rate Audit — 月度无风险利率

生成时间：2026-11-15
项目根目录：`D:\\虚拟C盘\\投资project`

## 1. 数据来源核对

| 项目 | 结果 |
|---|---|
| FRED Series ID | **DGS1MO**（1-Month Treasury Constant Maturity Rate） |
| 对应 db.nomics | `FED/H15/RIFLGFCM01_N.M`（原 Excel Source 标注） |
| 定义 | Monthly – U.S. government securities/Treasury constant maturities/Nominal – 1-month |
| 频率 | 月度（db.nomics 序列本身为月度均值） |
| 单位 | 年化收益率，百分比（%） |
| 日度来源 | DGS1MO 为日度收益率，月度值为该月内日度收益率均值 |

**结论**：原 Excel 中 `1M Treasury Yield` 列对应的 FRED Series ID 确为 **DGS1MO**；
数据为日度年化收益率的**月度平均值**，单位为**百分比**，与原 Excel 完全一致。

## 2. 覆盖与质量检查

| 检查项 | 结果 |
|---|---|
| 覆盖范围 | 2005-01 至 2025-12，共 **252** 个月 |
| 缺失值 | **0**（`yld` 无缺失） |
| 重复月份 | **0** |
| 数值范围 | {d['yld'].min():.2f}% – {d['yld'].max():.2f}% |
| 异常值 | 无（全部为正且 < 100%，符合 1M 短期利率特征） |
| 与 Excel 自带 RF 列核对 | `rf == yld/1200`，最大绝对差 < 1e-12 |

**说明**：无风险利率列无缺失。宏观信号（CPI）在 2025-10 官方缺失，
导致 `Inflation signal (t-2)` 在 2025-12 缺失（详见方法论文档），与无风险利率无关。

## 3. 月度无风险利率构建

转换公式：

    Rf_monthly = Annualized_Yield_Percent / 1200

字段说明（`Monthly_Risk_Free_Rate.csv`）：

| 字段 | 定义 |
|---|---|
| `Month` | 数据对应月份 |
| `annual_yield_pct` | 原始年化收益率（%） |
| `monthly_risk_free_rate` | 月度无风险收益率（小数）= annual_yield_pct / 1200 |
| `source` | 数据来源：FRED DGS1MO 月度均值 |
| `conversion_formula` | 使用的转换公式 |
| `note` | 说明 |

**重要说明**：这是**基于 1M Treasury Yield 的月度近似无风险收益率**，
而非精确的国债持有期总收益（T-bill 持有期总收益需考虑到期滚动与折价买入价，本近似用票面年化收益率简单折算）。

## 4. 时间可得性（as-of）

DGS1MO 为**日度**数据，通常在下一个工作日更新。某月月度均值须待该月**全部交易日结束后**才完整。

**可得性规则**：决策日 `asof`（某月末）时，当月月度均值尚未完整，
可得的最近完整月度均值为**前一个月**（m-1）。

    asof_available_rf_month(asof) = 前一个自然月的月度均值

示例 as-of 查询（`asof_query`）：

| 决策日 | 可用无风险利率所属月份 |
|---|---|
| 2013-01-31 | 2012-12 |
| 2020-04-30 | 2020-03 |
| 2025-12-31 | 2025-11 |

**限制记录**：原 Excel 只有**最终月度值**，无 DGS1MO 的 PIT vintage 版本；
无法恢复历史精确发布时间。本 as-of 规则采用**保守假设**（月结束后才完整可得），
**不会提前使用未公布数据**，但**不能声称这是真实时点 PIT**。此处不伪造任何发布时刻信息。

## 5. 与 Task 3 的衔接

- 同一份 `Monthly_Risk_Free_Rate.csv` 用于方案 A 与方案 B。
- 为满足"资产收益与无风险利率月份一致 + 决策日可得"，统一采用：
  **决策日 m 月末，资产收益与无风险利率均取 m-1 月**（m 月无风险利率不可得，故资产收益同步取 m-1 保持一致）。
- Regime 信号采用原 Excel 的 `Growth signal (t-2)` / `Inflation signal (t-2)`（已滞后 2 个月，决策日可得）。
"""
    (PROJECT_ROOT / 'Risk_Free_Rate_Audit.md').write_text(audit, encoding='utf-8')
    print('Saved Risk_Free_Rate_Audit.md')

    # ---- 输出 4: Task3_Sharpe_Methodology.md ----
    # 汇总样本不足情况（按方案分别统计，不能合并 A+B）
    gth_a, ith_a = thresholds_a(d)
    def insuff_row(scheme):
        sub = counts[counts['scheme'] == scheme]
        return {k: int(sub[f'{k}_insufficient'].sum()) for k in
                ['Expansion', 'Overheating', 'Slowdown', 'Stagflation']}
    insuff_a = insuff_row('A')
    insuff_b = insuff_row('B')
    meth = f"""# Task 3 Sharpe Ratio 方法论文档

生成时间：2026-11-15
项目根目录：`D:\\虚拟C盘\\投资project`

## 1. 统一口径

两种 Regime 方案（A / B）使用**同一份**月度无风险利率（`Monthly_Risk_Free_Rate.csv`），
同一套资产收益（原 Excel Monthly Panel 的 ETF 月度收益率），同一估计窗口与计算口径。

### 1.1 无风险利率

    Rf_monthly = Annualized_Yield_Percent / 1200

基于 1M Treasury Yield 的月度**近似**无风险收益率，非精确国债持有期总收益。

### 1.2 资产收益与无风险利率的月份一致性

决策日 `m` 月末时：
- `m` 月无风险利率月度均值**尚未完整**（DGS1MO 月均须待月结束后才可得）；
- 为保持"资产收益与无风险利率月份一致"且"决策日可得"，统一取 **m-1 月**：

    Excess_Return(m-1) = ETF_Monthly_Return(m-1) - Rf_monthly(m-1)

### 1.3 年化 Sharpe

    Monthly Excess Return = ETF Monthly Return - Monthly Risk-free Rate
    Annualized Sharpe Ratio = sqrt(12) × Mean(Excess Return) / Std(Excess Return)

- 均值 / 标准差基于估计窗口内的月度超额收益；
- 标准差为样本标准差（ddof=1）。

### 1.4 资产表现估计窗口

两种方案统一使用 `EST_WINDOW = {EST_WINDOW}` 个月的估计窗口。

> **待商定假设**：Guide 未规定估计窗口长度；本文档默认取 {EST_WINDOW} 个月（3 年），
> 作为可配置参数（`EST_WINDOW`）。如项目组商定其他长度，仅需调整该参数重跑，口径保持一致。

## 2. Regime 分类（阈值规则）

Regime 四象限（Growth × Inflation 相对阈值高低）：

| 增长 \\ 通胀 | 低通胀 | 高通胀 |
|---|---|---|
| 高增长 | Expansion | Overheating |
| 低增长 | Slowdown | Stagflation |

信号：原 Excel `Growth signal (t-2)` / `Inflation signal (t-2)`（宏观同比滞后 2 个月，决策日可得）。

### 2.1 方案 A — 固定阈值

- 阈值：**2005-2012 校准期** PIT 数据的中位数（过去-only 规则）。
  - Growth 阈值 = {gth_a:.6f}（校准期中位数）
  - Inflation 阈值 = {ith_a:.6f}
- 2013-2025 阈值**不再改变**。
- 每个月根据截至当时的**历史同类 Regime** 资产表现更新排名。

### 2.2 方案 B — 滚动阈值

- 阈值：**过去 {ROLL_THRESH_WINDOW} 个月** PIT 数据的中位数（过去-only，不含当月），每月重新计算。
- 每月用**当期阈值**重新分类估计窗口内的历史 Regime。
- 根据当时可获得的历史收益重新计算各资产 Sharpe。

### 2.3 阈值规则说明

两者均为"过去-only"规则（只用决策日之前可得数据），符合 Guide 要求。
方案 A 固定、方案 B 滚动。中位数为默认规则；如项目组商定其他（如均值），仅需调整 `thresholds_a/b`。

## 3. 各 Regime 样本数量

对每个回测期决策月（{BT_START.date()} – {BT_END.date()}），
统计过去 `EST_WINDOW = {EST_WINDOW}` 个月落入各 Regime 的月份数（`Regime_Sample_Counts.csv`）。

**不足判定**：某 Regime 样本数 < `MIN_REGIME_SAMPLES = {MIN_REGIME_SAMPLES}` 个月 → 标记 `insufficient = True`。

**不足标记的处理**：标记后**不擅自填充或编造**该 Regime 的 Sharpe；在结果中保留 `insufficient=True` 标记，
由使用者决定是否剔除该 Regime 或延长估计窗口。

### 3.1 样本不足统计摘要

| 方案 | Expansion 不足月数 | Overheating 不足月数 | Slowdown 不足月数 | Stagflation 不足月数 |
|---|---|---|---|---|
| A | {insuff_a['Expansion']} | {insuff_a['Overheating']} | {insuff_a['Slowdown']} | {insuff_a['Stagflation']} |
| B | {insuff_b['Expansion']} | {insuff_b['Overheating']} | {insuff_b['Slowdown']} | {insuff_b['Stagflation']} |

> 注：回测期共 156 个决策月。方案 A 固定校准阈值（2005-2012 中位数）下，
> 2013-2025 增长整体低于阈值（均值 0.0037 vs 阈值 0.0251，仅 23% 月份高增长），
> 故 Expansion/Overheating 样本天然稀少。这是数据事实，非计算错误；如实标记，不填充。

> 完整逐月明细见 `Regime_Sample_Counts.csv`（含各 Regime 样本数、阈值、`insufficient` 标记）。

## 4. 交付物清单

| 文件 | 内容 |
|---|---|
| `Monthly_Risk_Free_Rate.csv` | 月度无风险利率（年化%、月度小数、来源、公式、说明） |
| `Regime_Sample_Counts.csv` | 两种方案逐决策月各 Regime 样本数与不足标记（支撑数据） |
| `Risk_Free_Rate_Audit.md` | 无风险利率核对与构建审计 |
| `Task3_Sharpe_Methodology.md` | 本方法论文档 |

## 5. 范围说明

- **本次未运行最终投资组合回测**（未计算组合权重 / 净值 / 绩效）。
- **未修改原始 Excel**（`Investments_数据集.xlsx` 只读）。
- Regime 样本数与不足标记为方法论文档支撑数据，供后续 Task 4 回测直接引用。
"""
    (PROJECT_ROOT / 'Task3_Sharpe_Methodology.md').write_text(meth, encoding='utf-8')
    print('Saved Task3_Sharpe_Methodology.md')


if __name__ == '__main__':
    main()
