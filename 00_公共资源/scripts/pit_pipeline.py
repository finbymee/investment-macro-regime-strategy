# -*- coding: utf-8 -*-
"""Investment Project：可重复执行的 Point-in-Time 宏观数据管道。

新文件根目录固定为脚本所在项目（D:/虚拟C盘/投资project）。
ALFRED 是主数据源；原始响应按月缓存且不可覆盖。旧阶段缓存只读迁移复用。

命令：
  python scripts/pit_pipeline.py download            # 断点续传全部月末 vintage
  python scripts/pit_pipeline.py build               # 从缓存重建 PIT 存储与快照
  python scripts/pit_pipeline.py all                 # download + build

ALFRED 端点 vintage_date=D 表示：返回在 D 日数据库中可见的该序列版本。
本管道不伪造官方 release_date；alfredgraph.csv 不提供该字段，故保留为空。
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA = PROJECT_ROOT / 'data'
RAW = DATA / 'raw' / 'ALFRED'
LEGACY = DATA / 'legacy'
STORE_PATH = DATA / 'PIT' / 'pit_store.parquet'
SNAPSHOT_DIR = PROJECT_ROOT / 'PIT_Monthly_Snapshots'
LOG_DIR = PROJECT_ROOT / 'logs'
for _p in (RAW, STORE_PATH.parent, SNAPSHOT_DIR, LOG_DIR):
    _p.mkdir(parents=True, exist_ok=True)

ALFRED_URL = 'https://alfred.stlouisfed.org/graph/alfredgraph.csv'
TODAY = pd.Timestamp(dt.date.today())
OBS_START = pd.Timestamp('2004-01-01')  # 2005-01 YoY 所需12个月基期
OBS_END = pd.Timestamp('2026-10-01')
LATEST_VINTAGE = TODAY.normalize()
SERIES_META = {
    'INDPRO': {
        'title': 'Industrial Production: Total Index',
        'frequency': 'monthly', 'units': 'Index; base period varies by vintage (2017=100 latest)',
        'seasonal_adjustment': 'Seasonally adjusted', 'source': 'ALFRED/Federal Reserve Board G.17',
    },
    'CPIAUCSL': {
        'title': 'Consumer Price Index for All Urban Consumers: All Items in U.S. City Average',
        'frequency': 'monthly', 'units': 'Index 1982-1984=100',
        'seasonal_adjustment': 'Seasonally adjusted', 'source': 'ALFRED/U.S. Bureau of Labor Statistics',
    },
    'CPIAUCNS': {
        'title': 'Consumer Price Index for All Urban Consumers: All Items in U.S. City Average',
        'frequency': 'monthly', 'units': 'Index 1982-1984=100',
        'seasonal_adjustment': 'Not seasonally adjusted', 'source': 'ALFRED/U.S. Bureau of Labor Statistics',
    },
}
STORE_COLUMNS = [
    'series_id', 'obs_date', 'release_date', 'vintage_date', 'value',
    'source', 'frequency', 'units', 'seasonal_adjustment', 'first_seen_vintage_date',
    'release_date_status', 'value_status', 'ingested_at', 'cache_origin',
]
LOG = logging.getLogger('pit')
LOG.setLevel(logging.INFO)
if not LOG.handlers:
    _fmt = logging.Formatter('%(asctime)s %(levelname)s %(message)s')
    _fh = logging.FileHandler(LOG_DIR / 'pipeline.log', encoding='utf-8')
    _fh.setFormatter(_fmt)
    LOG.addHandler(_fh)
    _sh = logging.StreamHandler()
    _sh.setFormatter(_fmt)
    LOG.addHandler(_sh)


def snapshot_plan() -> list[pd.Timestamp]:
    """2004-01 至 2026-10 每月月末，加当前日；旧缓存中的额外日期另行保留。"""
    dates = list(pd.date_range('2004-01-31', '2026-10-31', freq='ME'))
    if LATEST_VINTAGE not in dates:
        dates.append(LATEST_VINTAGE)
    return sorted(dates)


def _read_legacy() -> pd.DataFrame:
    """迁移旧阶段缓存，不重新下载；标准化字段并保留来源轨迹。"""
    frames = []
    specs = [
        (LEGACY / 'pit_store.parquet', 'phase1_legacy_pit'),
        (LEGACY / 'alfred_vintage_panel_long.csv', 'phase1_alfred_sample'),
    ]
    for path, origin in specs:
        if not path.exists():
            continue
        d = pd.read_parquet(path) if path.suffix == '.parquet' else pd.read_csv(path)
        d = d.rename(columns={'series': 'series_id'})
        d['obs_date'] = pd.to_datetime(d['obs_date'])
        d['vintage_date'] = pd.to_datetime(d['vintage_date'])
        d['value'] = pd.to_numeric(d['value'], errors='coerce')
        d['cache_origin'] = origin
        if 'ingested_at' not in d:
            d['ingested_at'] = pd.Timestamp('2026-11-12')
        frames.append(d[['series_id', 'obs_date', 'vintage_date', 'value', 'ingested_at', 'cache_origin']])
    if not frames:
        return pd.DataFrame(columns=['series_id', 'obs_date', 'vintage_date', 'value', 'ingested_at', 'cache_origin'])
    d = pd.concat(frames, ignore_index=True)
    # 同一键在旧文件中重复时，先检查值是否冲突，再仅保留一条。
    def compatible(g):
        vals = g['value'].dropna().round(10).unique()
        return len(vals) <= 1
    bad = [k for k, g in d.groupby(['series_id', 'obs_date', 'vintage_date']) if not compatible(g)]
    if bad:
        raise ValueError(f'旧缓存同键值冲突: {bad[:5]}')
    return d.drop_duplicates(['series_id', 'obs_date', 'vintage_date'], keep='first')


def _cache_path(series_id: str, vintage_date: pd.Timestamp) -> Path:
    return RAW / series_id / f'{vintage_date:%Y-%m-%d}.csv'


def fetch_snapshot(series_id: str, vintage_date: pd.Timestamp, retries: int = 5,
                   timeout: int = 75) -> dict:
    """下载一个 ALFRED 快照；已有缓存直接复用，失败写日志，不生成假数据。"""
    vintage_date = pd.Timestamp(vintage_date).normalize()
    path = _cache_path(series_id, vintage_date)
    if path.exists() and path.stat().st_size > 20:
        return {'series_id': series_id, 'vintage_date': vintage_date, 'status': 'cached',
                'path': str(path), 'bytes': path.stat().st_size}
    params = {
        'id': series_id, 'cosd': OBS_START.date().isoformat(), 'coed': OBS_END.date().isoformat(),
        'vintage_date': vintage_date.date().isoformat(),
    }
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            response = requests.get(ALFRED_URL, params=params, headers=headers, timeout=timeout)
            response.raise_for_status()
            frame = pd.read_csv(io.StringIO(response.text))
            if len(frame.columns) != 2 or frame.columns[0] != 'observation_date':
                raise ValueError(f'异常响应结构: {frame.columns.tolist()}')
            expected_col = f'{series_id}_{vintage_date:%Y%m%d}'
            if frame.columns[1] != expected_col:
                raise ValueError(f'vintage列名不符: {frame.columns[1]} != {expected_col}')
            # 新文件采用临时名写入后原子替换；路径只限本项目目录。
            tmp = path.with_suffix('.tmp')
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(response.content)
            tmp.replace(path)
            result = {
                'series_id': series_id, 'vintage_date': vintage_date, 'status': 'downloaded',
                'http_status': response.status_code, 'rows': len(frame), 'bytes': len(response.content),
                'sha256': hashlib.sha256(response.content).hexdigest(), 'url': response.url,
                'path': str(path), 'fetched_at': pd.Timestamp.now().isoformat(), 'attempts': attempt,
            }
            LOG.info('%s %s rows=%d attempt=%d', series_id, vintage_date.date(), len(frame), attempt)
            return result
        except Exception as exc:
            last_error = f'{type(exc).__name__}: {exc}'
            LOG.warning('下载重试 %s %s attempt=%d error=%s', series_id, vintage_date.date(), attempt, last_error)
            time.sleep(min(2 ** attempt, 20))
    LOG.error('下载失败 %s %s error=%s', series_id, vintage_date.date(), last_error)
    return {'series_id': series_id, 'vintage_date': vintage_date, 'status': 'failed',
            'error': last_error, 'path': str(path)}


def download_all(series_ids=('INDPRO', 'CPIAUCSL'), start=None, end=None, pause=0.2):
    """断点续传；legacy 已有的(series,vintage)直接跳过，不重复请求。"""
    legacy = _read_legacy()
    legacy_keys = set(zip(legacy['series_id'], legacy['vintage_date']))
    records = []
    for series_id in series_ids:
        for vintage in snapshot_plan():
            if start and vintage < pd.Timestamp(start):
                continue
            if end and vintage > pd.Timestamp(end):
                continue
            # 当前日必须下载完整缓存；legacy latest 是短窗口样本，不能替代完整快照。
            if (series_id, vintage) in legacy_keys and vintage != LATEST_VINTAGE:
                records.append({'series_id': series_id, 'vintage_date': vintage, 'status': 'reused_legacy'})
                continue
            records.append(fetch_snapshot(series_id, vintage))
            time.sleep(pause)
    log_path = LOG_DIR / 'download_manifest.csv'
    new = pd.DataFrame(records)
    if log_path.exists() and not new.empty:
        old = pd.read_csv(log_path)
        new['vintage_date'] = new['vintage_date'].astype(str)
        combined = pd.concat([old, new], ignore_index=True)
        combined = combined.drop_duplicates(['series_id', 'vintage_date'], keep='last')
    else:
        combined = new
    if not combined.empty:
        combined.to_csv(log_path, index=False)
    failed = new[new.get('status', pd.Series(dtype=str)) == 'failed'] if not new.empty else new
    LOG.info('下载批次结束: total=%d failed=%d manifest=%s', len(new), len(failed), log_path)
    if len(failed):
        raise RuntimeError(f'仍有 {len(failed)} 个快照失败，详见日志；可重跑断点续传')
    return new


def _new_cache_frames(series_ids) -> pd.DataFrame:
    frames = []
    for series_id in series_ids:
        for path in sorted((RAW / series_id).glob('*.csv')):
            vintage = pd.Timestamp(path.stem)
            d = pd.read_csv(path)
            if len(d.columns) != 2:
                raise ValueError(f'缓存结构错误: {path}')
            d.columns = ['obs_date', 'value']
            d['obs_date'] = pd.to_datetime(d['obs_date'])
            d['value'] = pd.to_numeric(d['value'], errors='coerce')
            d['series_id'] = series_id
            d['vintage_date'] = vintage
            d['ingested_at'] = pd.Timestamp(path.stat().st_mtime, unit='s')
            d['cache_origin'] = 'alfred_raw_cache'
            frames.append(d[['series_id', 'obs_date', 'vintage_date', 'value', 'ingested_at', 'cache_origin']])
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def build_store(series_ids=('INDPRO', 'CPIAUCSL')) -> pd.DataFrame:
    """合并 legacy + raw cache；保留所有版本，包括同值版本与官方空值。"""
    frames = [_read_legacy(), _new_cache_frames(series_ids)]
    frames = [f for f in frames if len(f)]
    if not frames:
        raise RuntimeError('没有可用缓存')
    d = pd.concat(frames, ignore_index=True)
    d = d[d['series_id'].isin(series_ids)].copy()
    d['obs_date'] = pd.to_datetime(d['obs_date'])
    d['vintage_date'] = pd.to_datetime(d['vintage_date'])
    d['value'] = pd.to_numeric(d['value'], errors='coerce')
    # 原始完整响应优先于旧短窗口样本；同键值仍须一致。
    priority = {'alfred_raw_cache': 3, 'phase1_alfred_sample': 2, 'phase1_legacy_pit': 1}
    d['_origin_priority'] = d['cache_origin'].map(priority).fillna(0)
    d = d.sort_values(['series_id', 'obs_date', 'vintage_date', '_origin_priority'])
    for key, g in d.groupby(['series_id', 'obs_date', 'vintage_date'], sort=False):
        if g['value'].dropna().round(10).nunique() > 1:
            raise ValueError(f'同键多版本值冲突: {key}')
    d = d.drop_duplicates(['series_id', 'obs_date', 'vintage_date'], keep='last').drop(columns='_origin_priority')
    for col in ['frequency', 'units', 'seasonal_adjustment', 'source']:
        d[col] = d['series_id'].map(lambda x: SERIES_META[x][col])
    d['release_date'] = pd.NaT
    d['release_date_status'] = 'not_available_from_alfredgraph; see first_seen_vintage_date'
    # 官方空值也必须进入“首次出现”计算；否则永久缺失会在时点信息集中消失。
    first_seen = (d.groupby(['series_id', 'obs_date'])['vintage_date']
                  .min().rename('first_seen_vintage_date'))
    d = d.merge(first_seen, on=['series_id', 'obs_date'], how='left')
    d['value_status'] = np.where(d['value'].notna(), 'available', 'missing_in_source')
    d = d[STORE_COLUMNS].sort_values(['series_id', 'vintage_date', 'obs_date']).reset_index(drop=True)
    d.to_parquet(STORE_PATH, index=False)
    for sid, filename in [('INDPRO', 'PIT_INDPRO_History.csv'), ('CPIAUCSL', 'PIT_CPI_History.csv')]:
        d[d['series_id'] == sid].to_csv(PROJECT_ROOT / filename, index=False)
    LOG.info('PIT存储重建 rows=%d vintages=%s path=%s', len(d),
             d.groupby('series_id')['vintage_date'].nunique().to_dict(), STORE_PATH)
    return d


class PITStore:
    """Append-only 原始缓存之上的只读时点查询接口。"""

    def __init__(self, path: Path = STORE_PATH):
        self.path = Path(path)
        self.df = pd.read_parquet(self.path)
        for c in ['obs_date', 'vintage_date', 'first_seen_vintage_date', 'release_date']:
            self.df[c] = pd.to_datetime(self.df[c])

    def get(self, series_id: str, asof, obs_start=None, obs_end=None) -> pd.DataFrame:
        """asof 信息集：每个 obs 取 <=asof 的最后一个版本；官方缺失不向前/后填补。"""
        asof = pd.Timestamp(asof).normalize()
        d = self.df[(self.df['series_id'] == series_id) & (self.df['vintage_date'] <= asof)].copy()
        if obs_start is not None:
            d = d[d['obs_date'] >= pd.Timestamp(obs_start)]
        if obs_end is not None:
            d = d[d['obs_date'] <= pd.Timestamp(obs_end)]
        if d.empty:
            return d
        d = d.sort_values(['obs_date', 'vintage_date']).drop_duplicates('obs_date', keep='last')
        return d.sort_values('obs_date').reset_index(drop=True)

    def get_snapshot(self, series_id: str, asof) -> pd.DataFrame:
        """返回 <=asof 的最近一个完整 ALFRED vintage，保证 YoY 在同一 vintage 内。"""
        asof = pd.Timestamp(asof).normalize()
        dates = self.df.loc[(self.df['series_id'] == series_id) &
                            (self.df['vintage_date'] <= asof), 'vintage_date']
        if dates.empty:
            return self.df.iloc[0:0].copy()
        vintage = dates.max()
        return self.df[(self.df['series_id'] == series_id) &
                       (self.df['vintage_date'] == vintage)].sort_values('obs_date').copy()

    def get_yoy(self, series_id: str, asof, obs_date=None) -> dict:
        """单 vintage YoY；默认自动退回最近一个当前值与12个月基期均可用的观察月。"""
        asof = pd.Timestamp(asof).normalize()
        snap = self.get_snapshot(series_id, asof)
        empty = {
            'series_id': series_id, 'asof': asof, 'obs_date': pd.NaT, 'value': np.nan,
            'base_obs_date': pd.NaT, 'base_value': np.nan, 'yoy': np.nan,
            'vintage_date': pd.NaT, 'base_vintage_date': pd.NaT, 'release_date': pd.NaT,
            'first_seen_vintage_date': pd.NaT, 'actual_available_date': pd.NaT,
            'status': 'no_vintage_available',
        }
        if snap.empty:
            return empty
        vintage = snap['vintage_date'].iloc[0]
        values = snap.set_index('obs_date')['value']
        if obs_date is None:
            candidates = []
            for obs, val in values.items():
                base_date = obs - pd.DateOffset(months=12)
                if pd.notna(val) and pd.notna(values.get(base_date, np.nan)):
                    candidates.append(obs)
            if not candidates:
                empty.update({'vintage_date': vintage, 'status': 'no_observation_with_valid_yoy'})
                return empty
            obs = max(candidates)
        else:
            obs = pd.Timestamp(obs_date)
        base_obs = obs - pd.DateOffset(months=12)
        value = values.get(obs, np.nan)
        base_value = values.get(base_obs, np.nan)
        meta = snap[snap['obs_date'] == obs]
        first_seen = meta['first_seen_vintage_date'].iloc[0] if len(meta) else pd.NaT
        release_date = meta['release_date'].iloc[0] if len(meta) else pd.NaT
        status = 'ok' if pd.notna(value) and pd.notna(base_value) else 'missing_observation_or_base'
        return {
            'series_id': series_id, 'asof': asof, 'obs_date': obs, 'value': value,
            'base_obs_date': base_obs, 'base_value': base_value,
            'yoy': value / base_value - 1 if status == 'ok' else np.nan,
            'vintage_date': vintage, 'base_vintage_date': vintage,
            'release_date': release_date, 'first_seen_vintage_date': first_seen,
            'actual_available_date': first_seen, 'status': status,
        }


def build_monthly_snapshots(store: PITStore) -> pd.DataFrame:
    """Guide 决策信息集 2005-01 至 2025-12 每个月末；不固定 t-2。"""
    rows = []
    for asof in pd.date_range('2005-01-31', '2025-12-31', freq='ME'):
        day_rows = []
        for sid in ['INDPRO', 'CPIAUCSL']:
            result = store.get_yoy(sid, asof)
            result['decision_rule'] = 'month-end; latest published observation with valid same-vintage YoY'
            day_rows.append(result)
            rows.append(result)
        pd.DataFrame(day_rows).to_csv(SNAPSHOT_DIR / f'asof_{asof:%Y-%m-%d}.csv', index=False)
    out = pd.DataFrame(rows)
    out.to_csv(SNAPSHOT_DIR / 'PIT_Monthly_Snapshots.csv', index=False)
    return out


def write_manifest(store: PITStore):
    d = store.df
    manifest = (d.groupby(['series_id', 'vintage_date'], dropna=False)
                .agg(observations=('obs_date', 'size'), nonmissing_values=('value', 'count'),
                     obs_start=('obs_date', 'min'), obs_end=('obs_date', 'max'),
                     cache_origin=('cache_origin', lambda x: '|'.join(sorted(set(x)))))
                .reset_index())
    manifest.to_csv(LOG_DIR / 'snapshot_manifest.csv', index=False)
    summary = {
        'project_root': str(PROJECT_ROOT), 'store': str(STORE_PATH), 'rows': len(d),
        'vintages_per_series': d.groupby('series_id')['vintage_date'].nunique().to_dict(),
        'obs_range_per_series': {s: [str(g['obs_date'].min().date()), str(g['obs_date'].max().date())]
                                 for s, g in d.groupby('series_id')},
        'duplicate_primary_keys': int(d.duplicated(['series_id', 'obs_date', 'vintage_date']).sum()),
        'missing_values': int(d['value'].isna().sum()),
        'generated_at': pd.Timestamp.now().isoformat(),
    }
    (LOG_DIR / 'build_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['download', 'build', 'all'], nargs='?', default='all')
    parser.add_argument('--series', nargs='+', default=['INDPRO', 'CPIAUCSL'])
    parser.add_argument('--start')
    parser.add_argument('--end')
    args = parser.parse_args()
    LOG.info('PROJECT_ROOT=%s command=%s', PROJECT_ROOT, args.command)
    if args.command in ['download', 'all']:
        download_all(tuple(args.series), args.start, args.end)
    if args.command in ['build', 'all']:
        store = PITStore(build_store(tuple(args.series)).pipe(lambda x: STORE_PATH))
        snapshots = build_monthly_snapshots(store)
        write_manifest(store)
        LOG.info('月度决策快照 rows=%d days=%d', len(snapshots), snapshots['asof'].nunique())


if __name__ == '__main__':
    main()
