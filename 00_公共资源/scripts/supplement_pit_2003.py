# -*- coding: utf-8 -*-
"""补充 PIT 存储：2012-12-31 vintage 的 2003-11/12 历史指数水平。

背景：建立 PIT 数据集时 obs 起始设为 2004-01，导致 2003-11/12 未被摄取。
但 ALFRED 在 2012-12-31 时点真实可提供这些数据（用户已确认本地覆盖不足，
非真实缺失）。本脚本从 ALFRED 补充 2012-12-31 vintage 的 2003 年数据。

流程：
1. 用 cosd=2003-10-01 重新下载 2012-12-31 vintage（写入独立补充缓存，不覆盖原缓存）。
2. 验证补充响应中 2004-01~2012-11 的值与现有缓存完全一致（保证同一 vintage 数据源）。
3. 提取 2003-10~2003-12 新行。
4. 追加到 PITStore parquet（不覆盖、不删除已有记录）。
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')
sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))

RAW = PROJECT_ROOT / 'data/raw/ALFRED'
STORE_PATH = PROJECT_ROOT / 'data/PIT/pit_store.parquet'
ALFRED_URL = 'https://alfred.stlouisfed.org/graph/alfredgraph.csv'
TARGET_VINTAGE = pd.Timestamp('2012-12-31')

SERIES_META = {
    'INDPRO': {
        'title': 'Industrial Production: Total Index',
        'frequency': 'monthly',
        'units': 'Index; base period varies by vintage (2017=100 latest)',
        'seasonal_adjustment': 'Seasonally adjusted',
        'source': 'ALFRED/Federal Reserve Board G.17',
    },
    'CPIAUCSL': {
        'title': 'Consumer Price Index for All Urban Consumers: All Items in U.S. City Average',
        'frequency': 'monthly', 'units': 'Index 1982-1984=100',
        'seasonal_adjustment': 'Seasonally adjusted',
        'source': 'ALFRED/U.S. Bureau of Labor Statistics',
    },
}
STORE_COLUMNS = [
    'series_id', 'obs_date', 'release_date', 'vintage_date', 'value',
    'source', 'frequency', 'units', 'seasonal_adjustment', 'first_seen_vintage_date',
    'release_date_status', 'value_status', 'ingested_at', 'cache_origin',
]


def fetch_supplement(series_id: str, cosd='2003-10-01', coed='2012-12-31') -> pd.DataFrame:
    """下载 2012-12-31 vintage 的完整补充数据（不写入原缓存）。"""
    params = {'id': series_id, 'cosd': cosd, 'coed': coed,
              'vintage_date': TARGET_VINTAGE.date().isoformat()}
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
    r = requests.get(ALFRED_URL, params=params, headers=headers, timeout=75)
    r.raise_for_status()
    frame = pd.read_csv(io.StringIO(r.text))
    if len(frame.columns) != 2:
        raise ValueError(f'{series_id}: 异常响应结构 {frame.columns.tolist()}')
    frame.columns = ['obs_date', 'value']
    frame['obs_date'] = pd.to_datetime(frame['obs_date'])
    frame['value'] = pd.to_numeric(frame['value'], errors='coerce')
    frame['series_id'] = series_id
    return frame


def verify_overlap(supp: pd.DataFrame, series_id: str) -> bool:
    """验证补充响应中 2004-01~2012-11 的值与原缓存完全一致。"""
    orig_path = RAW / series_id / '2012-12-31.csv'
    orig = pd.read_csv(orig_path)
    orig.columns = ['obs_date', 'value']
    orig['obs_date'] = pd.to_datetime(orig['obs_date'])
    orig['value'] = pd.to_numeric(orig['value'], errors='coerce')
    m = supp.merge(orig, on='obs_date', suffixes=('_supp', '_orig'))
    both = m[m['value_supp'].notna() & m['value_orig'].notna()]
    if len(both) != len(orig):
        print(f'  [{series_id}] 重叠行数不符: supp重叠={len(both)} orig={len(orig)}')
        return False
    diff = (both['value_supp'] - both['value_orig']).abs()
    ok = diff.max() < 1e-12
    print(f'  [{series_id}] 重叠验证: 行={len(both)} max|diff|={diff.max():.6f} 一致={ok}')
    return ok


def build_new_rows(series_id: str, supp: pd.DataFrame) -> pd.DataFrame:
    """构造 2003 年新行，字段与 STORE_COLUMNS 一致。"""
    meta = SERIES_META[series_id]
    new = supp[(supp['obs_date'] >= '2003-10-01') & (supp['obs_date'] <= '2003-12-01')].copy()
    new['vintage_date'] = TARGET_VINTAGE
    new['release_date'] = pd.NaT
    new['release_date_status'] = 'not_available_from_alfredgraph; see first_seen_vintage_date'
    new['first_seen_vintage_date'] = TARGET_VINTAGE  # 在补充 vintage 首次出现
    new['value_status'] = np.where(new['value'].notna(), 'available', 'missing_in_source')
    new['source'] = meta['source']
    new['frequency'] = meta['frequency']
    new['units'] = meta['units']
    new['seasonal_adjustment'] = meta['seasonal_adjustment']
    new['ingested_at'] = pd.Timestamp.now()
    new['cache_origin'] = 'alfred_supplement_2003'
    return new[STORE_COLUMNS].sort_values('obs_date').reset_index(drop=True)


def main():
    df = pd.read_parquet(STORE_PATH)
    all_new = []
    print('=== 补充 2012-12-31 vintage 2003 数据 ===')
    for sid in ['INDPRO', 'CPIAUCSL']:
        print(f'--- {sid} ---')
        supp = fetch_supplement(sid)
        print(f'  下载: rows={len(supp)} obs {supp.obs_date.min().date()}~{supp.obs_date.max().date()}')
        ok = verify_overlap(supp, sid)
        if not ok:
            raise RuntimeError(f'{sid}: 补充响应与原缓存不一致，中止')
        new = build_new_rows(sid, supp)
        print(f'  新行(2003-10~12): {len(new)} 行')
        for _, r in new.iterrows():
            print(f'    obs={r.obs_date.date()} value={r.value}')
        # 检查是否已存在（不应有）
        existing = df[(df.series_id == sid) & (df.vintage_date == TARGET_VINTAGE) &
                      (df.obs_date.dt.year == 2003)]
        print(f'  现有 2003 行: {len(existing)} (应为0)')
        all_new.append(new)

    new_rows = pd.concat(all_new, ignore_index=True) if all_new else pd.DataFrame(columns=STORE_COLUMNS)
    if new_rows.empty:
        print('无新增行，结束')
        return

    # 追加（不覆盖不删除）：合并后按键去重，新行覆盖同键（其实无同键，因2003不存在）
    combined = pd.concat([df, new_rows], ignore_index=True)
    combined = combined.drop_duplicates(['series_id', 'obs_date', 'vintage_date'], keep='last')
    # 保持排序
    combined = combined.sort_values(['series_id', 'vintage_date', 'obs_date']).reset_index(drop=True)
    combined.to_parquet(STORE_PATH, index=False)
    print(f'\n已追加 {len(new_rows)} 行到 PITStore (总行 {len(df)} -> {len(combined)})')
    print('未覆盖、未删除任何现有记录。')

    # 验证
    df2 = pd.read_parquet(STORE_PATH)
    for sid in ['INDPRO', 'CPIAUCSL']:
        s = df2[(df2.series_id == sid) & (df2.vintage_date == TARGET_VINTAGE)]
        print(f'验证 {sid}: vintage==2012-12-31 行={len(s)} obs {s.obs_date.min().date()}~{s.obs_date.max().date()}')
        s03 = s[s.obs_date.dt.year == 2003]
        print(f'  2003 obs: {len(s03)} 行', s03[['obs_date', 'value']].to_dict('records') if len(s03) else '')


if __name__ == '__main__':
    main()
