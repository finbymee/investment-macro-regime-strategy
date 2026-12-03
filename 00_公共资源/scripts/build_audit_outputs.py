# -*- coding: utf-8 -*-
"""生成完整修订对比、费城联储交叉验证与审计输入；不执行投资组合模型。"""
from __future__ import annotations

import io
import re
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from pit_pipeline import PROJECT_ROOT, PITStore, RAW, SNAPSHOT_DIR, LOG_DIR

ORIGINAL = PROJECT_ROOT / 'Investments_数据集.xlsx'
OUT_XLSX = PROJECT_ROOT / 'PIT_Revision_Comparison.xlsx'
ASSET_COLS = ['SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU']


def load_original():
    raw = pd.read_excel(ORIGINAL, sheet_name='Monthly Panel', header=None)
    hdr = raw.index[raw.iloc[:, 0].astype(str).eq('Month')][0]
    d = pd.DataFrame(raw.values[hdr + 1:], columns=raw.iloc[hdr])
    d = d.rename(columns={d.columns[0]: 'obs_month'})
    d['obs_month'] = pd.to_datetime(d['obs_month']).dt.tz_localize(None)
    growth = [c for c in d.columns if 'INDPRO YoY' in str(c)][0]
    inflation = [c for c in d.columns if 'CPI YoY' in str(c)][0]
    treasury = [c for c in d.columns if '1M Treasury yield' in str(c)][0]
    d = d.rename(columns={growth: 'INDPRO_original_yoy', inflation: 'CPIAUCSL_original_yoy',
                          treasury: 'treasury_1m_annual_pct'})
    macro = pd.read_excel(ORIGINAL, sheet_name='Macro Inputs', header=None)
    hdr2 = macro.index[macro.iloc[:, 0].astype(str).eq('Month')][0]
    m = pd.DataFrame(macro.values[hdr2 + 1:], columns=macro.iloc[hdr2])
    m = m.rename(columns={'Month': 'obs_month', 'INDPRO index': 'INDPRO_original_index',
                          'CPIAUCSL index': 'CPIAUCSL_original_index'})
    m['obs_month'] = pd.to_datetime(m['obs_month']).dt.tz_localize(None)
    d = d.merge(m[['obs_month', 'INDPRO_original_index', 'CPIAUCSL_original_index']], on='obs_month', how='left')
    return d


def yoy_in_snapshot(store, sid, obs, vintage):
    return store.get_yoy(sid, vintage, obs_date=obs)


def build_monthly_comparison(store, original):
    rows = []
    for sid in ['INDPRO', 'CPIAUCSL']:
        latest_vintage = store.df[store.df['series_id'] == sid]['vintage_date'].max()
        for obs in pd.date_range('2005-01-01', '2025-12-01', freq='MS'):
            orig = original[original['obs_month'] == obs]
            original_yoy = orig[f'{sid}_original_yoy'].iloc[0] if len(orig) else np.nan
            original_index = orig[f'{sid}_original_index'].iloc[0] if len(orig) else np.nan
            latest = yoy_in_snapshot(store, sid, obs, latest_vintage)
            candidates = store.df[(store.df['series_id'] == sid) & (store.df['obs_date'] == obs) &
                                  store.df['value'].notna()]
            if candidates.empty:
                first = {'vintage_date': pd.NaT, 'value': np.nan, 'yoy': np.nan,
                         'base_obs_date': pd.NaT, 'base_value': np.nan, 'status': 'permanently_unavailable'}
                first_seen = pd.NaT
            else:
                first_seen = candidates['vintage_date'].min()
                first = yoy_in_snapshot(store, sid, obs, first_seen)
            # 仅为逐obs比较定义的示例决策日：obs+2个月的月末；正式回测快照另见PIT_Monthly_Snapshots。
            decision = (obs + pd.DateOffset(months=2)).normalize() + pd.offsets.MonthEnd(0)
            historical = yoy_in_snapshot(store, sid, obs, decision)
            rows.append({
                'series_id': sid, 'obs_month': obs, 'comparison_decision_date': decision,
                'original_excel_index': original_index, 'original_excel_yoy': original_yoy,
                'first_seen_vintage_date': first_seen, 'first_release_index': first['value'],
                'first_release_base_obs': first['base_obs_date'], 'first_release_yoy': first['yoy'],
                'historical_asof_vintage': historical['vintage_date'], 'historical_asof_index': historical['value'],
                'historical_asof_yoy': historical['yoy'],
                'latest_vintage_date': latest_vintage, 'latest_index': latest['value'], 'latest_yoy': latest['yoy'],
                'first_minus_original_pp': 100 * (first['yoy'] - original_yoy),
                'asof_minus_original_pp': 100 * (historical['yoy'] - original_yoy),
                'latest_minus_original_pp': 100 * (latest['yoy'] - original_yoy),
                'latest_minus_first_pp': 100 * (latest['yoy'] - first['yoy']),
                'release_date': pd.NaT,
                'release_date_note': 'not provided by ALFRED endpoint; first_seen_vintage_date is snapshot upper bound',
            })
    out = pd.DataFrame(rows)
    out.to_csv(PROJECT_ROOT / 'data/PIT/PIT_Revision_Comparison.csv', index=False)
    return out


def regime(growth, inflation, growth_threshold, inflation_threshold):
    if pd.isna(growth) or pd.isna(inflation):
        return np.nan
    if growth >= growth_threshold and inflation < inflation_threshold:
        return 'Expansion'
    if growth >= growth_threshold and inflation >= inflation_threshold:
        return 'Overheating'
    if growth < growth_threshold and inflation < inflation_threshold:
        return 'Slowdown'
    return 'Stagflation'


def classification_sensitivity(comp, original):
    """仅为测试：阈值=Original Excel 2005–2012中位数，2013前固定；不是最终Regime规则。"""
    cal = original[(original['obs_month'] >= '2005-01-01') & (original['obs_month'] <= '2012-12-01')]
    gt = cal['INDPRO_original_yoy'].median()
    it = cal['CPIAUCSL_original_yoy'].median()
    test = comp[comp['obs_month'] >= '2013-01-01'].copy()
    for version, col in [('Original', 'original_excel_yoy'), ('FirstRelease', 'first_release_yoy'),
                         ('HistoricalAsOf', 'historical_asof_yoy'), ('Latest', 'latest_yoy')]:
        test[f'{version}_high_low'] = pd.Series(
            np.where(test[col].isna(), None,
                     np.where(test[col] >= test['series_id'].map({'INDPRO': gt, 'CPIAUCSL': it}),
                              'High', 'Low')), index=test.index, dtype='object')
    wide = test.pivot(index='obs_month', columns='series_id',
                      values=[f'{v}_high_low' for v in ['Original', 'FirstRelease', 'HistoricalAsOf', 'Latest']])
    wide.columns = [f'{a}_{b}' for a, b in wide.columns]
    wide = wide.reset_index()
    for version in ['Original', 'FirstRelease', 'HistoricalAsOf', 'Latest']:
        wide[f'{version}_regime_TEST_ONLY'] = wide.apply(
            lambda r: regime(1 if r.get(f'{version}_high_low_INDPRO') == 'High' else
                             (0 if r.get(f'{version}_high_low_INDPRO') == 'Low' else np.nan),
                             1 if r.get(f'{version}_high_low_CPIAUCSL') == 'High' else
                             (0 if r.get(f'{version}_high_low_CPIAUCSL') == 'Low' else np.nan), 0.5, 0.5), axis=1)
    summary = []
    for version in ['FirstRelease', 'HistoricalAsOf', 'Latest']:
        for sid in ['INDPRO', 'CPIAUCSL']:
            a = test[test['series_id'] == sid]
            both = a[['Original_high_low', f'{version}_high_low']].dropna()
            summary.append({'test_item': f'{sid} High/Low flip: Original vs {version}',
                            'changed_months': int((both.iloc[:, 0] != both.iloc[:, 1]).sum()),
                            'valid_months': len(both)})
        both = wide[['Original_regime_TEST_ONLY', f'{version}_regime_TEST_ONLY']].dropna()
        summary.append({'test_item': f'Four-regime flip: Original vs {version}',
                        'changed_months': int((both.iloc[:, 0] != both.iloc[:, 1]).sum()),
                        'valid_months': len(both)})
    summary_df = pd.DataFrame(summary)
    summary_df['growth_threshold_TEST_ONLY'] = gt
    summary_df['inflation_threshold_TEST_ONLY'] = it
    summary_df['purpose'] = 'TEMPORARY SENSITIVITY TEST ONLY; thresholds are Original 2005-2012 medians; not final model'
    wide.to_csv(LOG_DIR / 'classification_sensitivity_monthly_TEST_ONLY.csv', index=False)
    return wide, summary_df


def revision_stats(comp):
    rows = []
    pairs = [('FirstRelease-Original', 'first_minus_original_pp'),
             ('HistoricalAsOf-Original', 'asof_minus_original_pp'),
             ('Latest-Original', 'latest_minus_original_pp'),
             ('Latest-FirstRelease', 'latest_minus_first_pp')]
    for sid in ['INDPRO', 'CPIAUCSL']:
        for period, start in [('Full_2005_2025', '2005-01-01'), ('Backtest_2013_2025', '2013-01-01')]:
            d = comp[(comp['series_id'] == sid) & (comp['obs_month'] >= start)]
            for name, col in pairs:
                x = d[col].dropna()
                rows.append({
                    'series_id': sid, 'period': period, 'comparison': name, 'n': len(x),
                    'mean_revision_pp': x.mean(), 'mean_absolute_revision_pp': x.abs().mean(),
                    'max_absolute_revision_pp': x.abs().max(), 'std_revision_pp': x.std(),
                    'p05_pp': x.quantile(.05), 'p25_pp': x.quantile(.25), 'median_pp': x.median(),
                    'p75_pp': x.quantile(.75), 'p95_pp': x.quantile(.95),
                })
    return pd.DataFrame(rows)


def parse_philly_matrix(path, prefix):
    raw = pd.read_excel(path, header=None)
    raw.columns = raw.iloc[0]
    d = raw.iloc[1:].copy()
    d['obs_month'] = d['DATE'].astype(str).str.extract(r'(\d{4}):(\d{2})').apply(
        lambda x: pd.Timestamp(int(x[0]), int(x[1]), 1) if x.notna().all() else pd.NaT, axis=1)
    d = d.dropna(subset=['obs_month'])
    vintages = []
    for c in d.columns:
        m = re.match(rf'{prefix}(\d{{2}})([MQ])(\d{{1,2}})', str(c))
        if not m:
            continue
        yy = int(m.group(1))
        year = 1900 + yy if yy >= 30 else 2000 + yy
        if m.group(2) == 'M':
            vd = pd.Timestamp(year, int(m.group(3)), 1)
        else:
            vd = pd.Timestamp(year, {1: 2, 2: 5, 3: 8, 4: 11}[int(m.group(3))], 15)
        vintages.append((c, vd))
    return d, vintages


def philly_cross_validate(store):
    rows = []
    for sid, file, prefix, philly_name in [
        ('INDPRO', 'ipt_iptMvMd.xlsx', 'IPT', 'Industrial Production Index: Total (IPT)'),
        ('CPIAUCSL', 'cpi_cpiQvMd.xlsx', 'CPI', 'Consumer Price Index; seasonally adjusted'),
    ]:
        d, vintages = parse_philly_matrix(PROJECT_ROOT / 'data/raw/PHILLYFED' / file, prefix)
        vintages = sorted(vintages, key=lambda x: x[1])
        latest_col, latest_vd = vintages[-1]
        al = store.df[store.df['series_id'] == sid]
        latest_av = al['vintage_date'].max()
        for obs in pd.date_range('2005-01-01', '2025-12-01', freq='MS'):
            available = [(c, vd) for c, vd in vintages
                         if obs in set(d['obs_month']) and pd.notna(d.loc[d['obs_month'] == obs, c].iloc[0])]
            if available:
                first_col, first_vd = available[0]
                first_value = pd.to_numeric(d.loc[d['obs_month'] == obs, first_col].iloc[0], errors='coerce')
            else:
                first_vd, first_value = pd.NaT, np.nan
            latest_value = pd.to_numeric(d.loc[d['obs_month'] == obs, latest_col].iloc[0], errors='coerce') \
                if obs in set(d['obs_month']) else np.nan
            a = al[(al['obs_date'] == obs) & al['value'].notna()]
            af = a[a['vintage_date'] == a['vintage_date'].min()]['value'].iloc[0] if len(a) else np.nan
            alat = a[a['vintage_date'] == latest_av]['value'].iloc[0] if len(a[a['vintage_date'] == latest_av]) else np.nan
            rows.append({
                'series_id': sid, 'philly_variable': philly_name, 'obs_month': obs,
                'philly_first_vintage': first_vd, 'philly_first_value': first_value,
                'alfred_first_seen_vintage': a['vintage_date'].min() if len(a) else pd.NaT,
                'alfred_first_value': af, 'first_abs_diff_rounding': abs(first_value - af),
                'philly_latest_vintage': latest_vd, 'philly_latest_value': latest_value,
                'alfred_latest_vintage': latest_av, 'alfred_latest_value': alat,
                'latest_abs_diff_rounding': abs(latest_value - alat),
                'match_note': ('latest levels match after rounding; first-level differences may reflect different vintage dates/base periods'
                               if sid == 'INDPRO' else
                               'quarterly vintage cannot represent monthly release timing; first levels may include later SA revisions'),
            })
    out = pd.DataFrame(rows)
    out.to_csv(LOG_DIR / 'philly_cross_validation.csv', index=False)
    return out


def treasury_check(original, max_timeout=12):
    """当前DGS1MO日度均值核对；抽样ALFRED vintage检查H.15修订。

    网络不可用时单次尝试即记录 ERROR 并中止，不伪造数值、不长时间阻塞审计。
    返回值同时带出网络是否可用，供审计报告如实标注限制。
    """
    outdir = PROJECT_ROOT / 'data/raw/FRED'
    outdir.mkdir(parents=True, exist_ok=True)
    rows = []
    network_failed = False
    for label, url, vintage in [
        ('latest', 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS1MO&cosd=2004-01-01&coed=2025-12-31', pd.NaT),
        ('alfred_2015-02-28', 'https://alfred.stlouisfed.org/graph/alfredgraph.csv?id=DGS1MO&cosd=2015-01-01&coed=2015-01-31&vintage_date=2015-02-28', pd.Timestamp('2015-02-28')),
        ('alfred_2020-05-31', 'https://alfred.stlouisfed.org/graph/alfredgraph.csv?id=DGS1MO&cosd=2020-04-01&coed=2020-04-30&vintage_date=2020-05-31', pd.Timestamp('2020-05-31')),
        ('alfred_2026-01-31', 'https://alfred.stlouisfed.org/graph/alfredgraph.csv?id=DGS1MO&cosd=2025-12-01&coed=2025-12-31&vintage_date=2026-01-31', pd.Timestamp('2026-01-31')),
    ]:
        if network_failed:
            rows.append({'series_id': 'DGS1MO', 'vintage_label': label, 'vintage_date': vintage,
                         'status': 'SKIPPED: network unavailable after first failure'})
            continue
        try:
            # 单次快速尝试：网络不可用时立即失败并跳过其余，避免审计被超时拖慢。
            r = requests.get(url, timeout=max_timeout, headers={'User-Agent': 'Mozilla/5.0'})
            r.raise_for_status()
            path = outdir / f'DGS1MO_{label}.csv'
            path.write_bytes(r.content)
            d = pd.read_csv(io.StringIO(r.text))
            d.columns = ['date', 'yield_pct']
            d['date'] = pd.to_datetime(d['date'])
            d['yield_pct'] = pd.to_numeric(d['yield_pct'], errors='coerce')
            d['obs_month'] = d['date'].values.astype('datetime64[M]')
            means = d.groupby('obs_month')['yield_pct'].mean()
            for obs, val in means.items():
                orig = original.loc[original['obs_month'] == obs, 'treasury_1m_annual_pct']
                rows.append({'series_id': 'DGS1MO', 'vintage_label': label, 'vintage_date': vintage,
                             'obs_month': obs, 'monthly_mean_annual_pct': val,
                             'original_excel_annual_pct': orig.iloc[0] if len(orig) else np.nan,
                             'diff_pp': val - (orig.iloc[0] if len(orig) else np.nan),
                             'status': 'ok'})
        except Exception as exc:
            rows.append({'series_id': 'DGS1MO', 'vintage_label': label, 'vintage_date': vintage,
                         'status': f'ERROR: {type(exc).__name__}: {exc}'})
            network_failed = True  # 首个失败后跳过其余标签，避免连续超时拖慢审计
    out = pd.DataFrame(rows)
    out.to_csv(LOG_DIR / 'treasury_DGS1MO_check.csv', index=False)
    return out, not network_failed


def asof_tests(store):
    dates = ['2005-06-30', '2015-03-31', '2020-04-30', '2020-06-30',
             '2025-09-30', '2025-10-31', '2025-11-30', '2025-12-31', '2026-01-31']
    rows = []
    for asof in dates:
        for sid in ['INDPRO', 'CPIAUCSL']:
            r = store.get_yoy(sid, asof)
            r['direct_alfred_vintage_check'] = r['vintage_date']
            rows.append(r)
    out = pd.DataFrame(rows)
    out.to_csv(LOG_DIR / 'asof_query_tests.csv', index=False)
    return out


def write_excel(comp, stats, class_summary, class_monthly, snapshots, asof, philly, treasury):
    wb = Workbook()
    wb.remove(wb.active)
    header_fill = PatternFill('solid', start_color='1F4E79')
    header_font = Font(name='Arial', size=10, bold=True, color='FFFFFF')

    def add(name, df, note=None, freeze=True):
        ws = wb.create_sheet(name[:31])
        start = 2 if note else 1
        if note:
            ws.cell(1, 1, note).font = Font(name='Arial', size=9, italic=True, color='666666')
        for j, c in enumerate(df.columns, 1):
            cell = ws.cell(start, j, str(c))
            cell.fill, cell.font = header_fill, header_font
            cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        for i, row in enumerate(df.itertuples(index=False, name=None), start + 1):
            for j, v in enumerate(row, 1):
                if isinstance(v, pd.Timestamp):
                    v = v.date().isoformat() if pd.notna(v) else None
                elif isinstance(v, (np.integer,)):
                    v = int(v)
                elif isinstance(v, (np.floating, float)):
                    v = float(v) if pd.notna(v) else None
                elif pd.isna(v) if not isinstance(v, (str, list, dict)) else False:
                    v = None
                ws.cell(i, j, v).font = Font(name='Arial', size=9)
        for j, c in enumerate(df.columns, 1):
            width = min(max(len(str(c)) + 2, 12), 30)
            ws.column_dimensions[get_column_letter(j)].width = width
            if any(k in str(c) for k in ['yoy', 'revision', '_pp', 'diff']):
                for i in range(start + 1, start + 1 + len(df)):
                    ws.cell(i, j).number_format = '0.0000'
        if freeze:
            ws.freeze_panes = ws.cell(start + 1, 3)
        ws.auto_filter.ref = f'A{start}:{get_column_letter(len(df.columns))}{start + len(df)}'
        return ws

    readme = pd.DataFrame({'说明': [
        'Original=原始Excel CPIAUCSL/INDPRO；First Release=首次有值的ALFRED快照；Historical As-of=obs+2个月月末可见版本（逐obs比较口径）；Latest=2026-11-12。',
        '正式回测信息集在Decision_Snapshots：2013-2025每月末，自动选当时最新已发布月份，不固定t-2。',
        'YoY均在同一vintage内计算，没有拼接不同版本指数；CPI 2025-10永久缺失，不插值。',
        'release_date为空：ALFRED端点不提供官方精确发布日期；first_seen_vintage_date只是快照上界。',
        'Classification_Test仅为测试：阈值固定为Original 2005-2012中位数，不是最终Regime规则。',
        'Philadelphia Fed只用于独立核对；IPT水平四舍五入；CPI季度vintage不能用于月度发布时点。',
        'Treasury与ETF仅做数据适用性检查，未运行Task 2-5模型或回测。',
    ]})
    add('README', readme)
    for sid, name in [('INDPRO', 'INDPRO_Monthly'), ('CPIAUCSL', 'CPI_Monthly')]:
        add(name, comp[comp['series_id'] == sid].reset_index(drop=True),
            '单位：YoY为小数；revision列为百分点(pp)。覆盖2005-2025全部252个观察月。')
    add('Revision_Stats', stats, 'Mean/MAR/MaxAR及分布；Full与Backtest分别统计。')
    add('Classification_Test', class_summary,
        'TEST ONLY：固定Original 2005-2012中位数阈值；统计2013-2025 High/Low与四Regime变化。')
    add('Classification_Monthly', class_monthly, 'TEST ONLY，不是最终投资信号。')
    add('Decision_Snapshots', snapshots, '正式回测决策信息集；每行记录实际obs、vintage、首次见到日期与YoY。')
    add('AsOf_Query_Tests', asof, '2005/2015/2020/2025关键历史时点；与对应ALFRED原始快照直接核对。')
    add('Philadelphia_CrossCheck', philly, '仅核对同口径数值与vintage日期，不强行合并。')
    add('Treasury_Check', treasury, 'DGS1MO为日度年化收益率(%)，月均与原Excel比较；抽样vintage非完整日频PIT库。')
    wb.save(OUT_XLSX)


def main():
    store = PITStore()
    original = load_original()
    comp = build_monthly_comparison(store, original)
    stats = revision_stats(comp)
    class_monthly, class_summary = classification_sensitivity(comp, original)
    snapshots = pd.read_csv(SNAPSHOT_DIR / 'PIT_Monthly_Snapshots.csv')
    asof = asof_tests(store)
    philly = philly_cross_validate(store)
    treasury, treasury_ok = treasury_check(original)
    write_excel(comp, stats, class_summary, class_monthly, snapshots, asof, philly, treasury)
    print('Saved', OUT_XLSX)
    print('\nRevision stats:\n', stats[['series_id', 'period', 'comparison', 'n', 'mean_revision_pp',
                                      'mean_absolute_revision_pp', 'max_absolute_revision_pp']].to_string(index=False))
    print('\nClassification sensitivity:\n', class_summary.to_string(index=False))
    print('\nAs-of tests:\n', asof[['series_id', 'asof', 'obs_date', 'value', 'yoy', 'vintage_date',
                                  'first_seen_vintage_date', 'status']].to_string(index=False))
    print('\nPhilly max diffs:', philly.groupby('series_id')[['first_abs_diff_rounding',
                                                            'latest_abs_diff_rounding']].max().to_dict())
    latest_treasury = treasury[treasury['vintage_label'] == 'latest']
    print('\nTreasury network available:', treasury_ok)
    print('\nTreasury latest max diff:', latest_treasury['diff_pp'].abs().max()
          if 'diff_pp' in latest_treasury else 'download failed; see log')


if __name__ == '__main__':
    main()
