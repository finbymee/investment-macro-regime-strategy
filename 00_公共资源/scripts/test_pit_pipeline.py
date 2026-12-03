# -*- coding: utf-8 -*-
"""PIT系统自动化测试：历史查询、未来屏蔽、永久缺失、修订、同vintage YoY与覆盖。"""
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from pit_pipeline import PITStore, PROJECT_ROOT, snapshot_plan


class TestPITPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = PITStore()

    def test_01_complete_observation_coverage(self):
        expected = pd.date_range('2005-01-01', '2025-12-01', freq='MS')
        for sid in ['INDPRO', 'CPIAUCSL']:
            latest = self.store.get_snapshot(sid, '2026-11-12')
            actual = latest[(latest['obs_date'] >= '2005-01-01') &
                            (latest['obs_date'] <= '2025-12-01')]['obs_date']
            self.assertEqual(list(actual), list(expected), sid)

    def test_02_complete_month_end_vintage_coverage(self):
        for sid in ['INDPRO', 'CPIAUCSL']:
            dates = set(self.store.df.loc[self.store.df['series_id'] == sid, 'vintage_date'])
            missing = [d for d in snapshot_plan() if d not in dates]
            self.assertEqual(missing, [], f'{sid}缺vintage: {missing[:3]}')

    def test_03_no_duplicate_keys_or_series_mixing(self):
        d = self.store.df
        self.assertEqual(d.duplicated(['series_id', 'obs_date', 'vintage_date']).sum(), 0)
        self.assertEqual(set(d['series_id']), {'INDPRO', 'CPIAUCSL'})
        self.assertTrue((d['frequency'] == 'monthly').all())
        self.assertEqual(d.loc[d['series_id'] == 'CPIAUCSL', 'seasonal_adjustment'].unique().tolist(),
                         ['Seasonally adjusted'])

    def test_04_historical_query_and_future_mask(self):
        d = self.store.get('INDPRO', '2015-03-31')
        self.assertTrue((d['vintage_date'] <= pd.Timestamp('2015-03-31')).all())
        self.assertEqual(d['obs_date'].max(), pd.Timestamp('2015-02-01'))
        self.assertTrue((self.store.get_snapshot('CPIAUCSL', '2015-03-31')['vintage_date'] ==
                         pd.Timestamp('2015-03-31')).all())

    def test_05_early_2005_release_lag(self):
        self.assertEqual(self.store.get_yoy('INDPRO', '2005-06-30')['obs_date'], pd.Timestamp('2005-05-01'))
        self.assertEqual(self.store.get_yoy('CPIAUCSL', '2005-06-30')['obs_date'], pd.Timestamp('2005-05-01'))

    def test_06_revision_is_historical_not_latest(self):
        old = self.store.get_yoy('INDPRO', '2020-05-31', '2020-04-01')
        latest = self.store.get_yoy('INDPRO', '2026-11-12', '2020-04-01')
        self.assertEqual(old['vintage_date'], pd.Timestamp('2020-05-31'))
        self.assertNotEqual(round(old['value'], 6), round(latest['value'], 6))

    def test_07_yoy_same_vintage_and_manual_identity(self):
        for sid in ['INDPRO', 'CPIAUCSL']:
            for asof in ['2015-03-31', '2020-06-30', '2025-12-31']:
                r = self.store.get_yoy(sid, asof)
                self.assertEqual(r['status'], 'ok')
                self.assertEqual(r['vintage_date'], r['base_vintage_date'])
                self.assertEqual(r['obs_date'] - pd.DateOffset(months=12), r['base_obs_date'])
                self.assertAlmostEqual(r['yoy'], r['value'] / r['base_value'] - 1, places=12)

    def test_08_cpi_october_2025_permanent_missing_no_fill(self):
        for asof in ['2025-11-30', '2025-12-31', '2026-11-12']:
            d = self.store.get('CPIAUCSL', asof)
            row = d[d['obs_date'] == pd.Timestamp('2025-10-01')]
            # 该obs在ALFRED首次出现是2025-12-20（空值记录）；更早信息集根本没有这一obs行。
            if asof == '2025-11-30':
                self.assertEqual(len(row), 0)
                continue
            self.assertEqual(len(row), 1)
            self.assertTrue(pd.isna(row.iloc[0]['value']))
            self.assertEqual(row.iloc[0]['value_status'], 'missing_in_source')

    def test_09_shutdown_asof_rollback(self):
        # CPI：2025-11月末最新可用为9月，10月永久缺失；12月末最新为11月。
        self.assertEqual(self.store.get_yoy('CPIAUCSL', '2025-11-30')['obs_date'], pd.Timestamp('2025-09-01'))
        self.assertEqual(self.store.get_yoy('CPIAUCSL', '2025-12-31')['obs_date'], pd.Timestamp('2025-11-01'))
        # INDPRO：11月末仍只到8月；12月末到11月；2026年1月末集中补发至12月。
        self.assertEqual(self.store.get_yoy('INDPRO', '2025-11-30')['obs_date'], pd.Timestamp('2025-08-01'))
        self.assertEqual(self.store.get_yoy('INDPRO', '2025-12-31')['obs_date'], pd.Timestamp('2025-11-01'))
        self.assertEqual(self.store.get_yoy('INDPRO', '2026-01-31')['obs_date'], pd.Timestamp('2025-12-01'))

    def test_10_no_interpolation_or_fixed_shift(self):
        r = self.store.get_yoy('CPIAUCSL', '2025-11-30')
        self.assertNotEqual(r['obs_date'], pd.Timestamp('2025-10-01'))
        self.assertTrue(pd.notna(r['yoy']))
        # 当前快照库中首次可见的保守上界为2025-10-31；不是官方精确发布日期。
        self.assertEqual(r['actual_available_date'], pd.Timestamp('2025-10-31'))

    def test_11_release_date_not_fabricated(self):
        d = self.store.get('INDPRO', '2015-03-31')
        self.assertTrue(d['release_date'].isna().all())
        self.assertTrue(d['release_date_status'].str.contains('not_available').all())
        self.assertTrue(d['first_seen_vintage_date'].notna().all())

    def test_12_decision_snapshot_count_and_metadata(self):
        d = pd.read_csv(PROJECT_ROOT / 'PIT_Monthly_Snapshots/PIT_Monthly_Snapshots.csv')
        self.assertEqual(len(d), 312)
        self.assertEqual(d['asof'].nunique(), 156)
        self.assertEqual(set(d['series_id']), {'INDPRO', 'CPIAUCSL'})
        self.assertTrue(d['yoy'].notna().all())
        self.assertTrue((d['obs_date'] <= d['asof']).all())

    def test_13_original_excel_same_series_latest_values(self):
        comp = pd.read_csv(PROJECT_ROOT / 'data/PIT/PIT_Revision_Comparison.csv')
        for sid in ['INDPRO', 'CPIAUCSL']:
            d = comp[comp['series_id'] == sid]
            diff = (d['original_excel_yoy'] - d['latest_yoy']).abs().dropna()
            self.assertLess(diff.max(), 1e-10)

    def test_14_histories_retain_multiple_versions(self):
        for sid in ['INDPRO', 'CPIAUCSL']:
            d = self.store.df[self.store.df['series_id'] == sid]
            counts = d[d['obs_date'].between('2005-01-01', '2025-12-01')].groupby('obs_date').size()
            self.assertGreater(int(counts.max()), 12)
            self.assertTrue((PROJECT_ROOT / f'PIT_{"INDPRO" if sid == "INDPRO" else "CPI"}_History.csv').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
