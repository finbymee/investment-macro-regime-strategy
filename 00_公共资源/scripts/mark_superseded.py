# -*- coding: utf-8 -*-
"""标记旧固定 t-2 版本文件为 SUPERSEDED_FIXED_T2（复制，不覆盖）。"""
from pathlib import Path
import shutil

PROJECT_ROOT = Path(r'd:/虚拟C盘/投资project')

# 旧 t-2 版本文件（阈值 0.025283/0.026927 及关联交付）
old_t2_files = [
    'Scheme_A_PIT_Regime_Classification.csv',
    'Scheme_A_PIT_Final_Sharpe.csv',
    'Scheme_A_PIT_Monthly_Allocation.csv',
    'Scheme_A_PIT_Historical_Regime_2008_2025.csv',
    'Scheme_A_PIT_Threshold_SameSample.csv',
    'Scheme_A_PIT_Threshold_T2_SameSample.csv',
    'Scheme_A_PIT_2013_01_Slowdown_Samples.csv',
    'Scheme_A_PIT_Regime_Top2_Frequency.csv',
    'Scheme_A_PIT_Sharpe_RF_2013_01_Case.csv',
    'Scheme_A_PIT_Calibration_Audit.md',
    'Scheme_A_PIT_Revalidation_Report.md',
    'Scheme_A_PIT_Supplemental_Audit.md',
    'Scheme_A_PIT_T2_Audit.md',
]

for f in old_t2_files:
    src = PROJECT_ROOT / f
    if src.exists():
        dst = PROJECT_ROOT / f'SUPERSEDED_FIXED_T2_{f}'
        shutil.copy2(src, dst)
        print(f'  copied -> SUPERSEDED_FIXED_T2_{f}')

notice = """# SUPERSEDED_FIXED_T2 — 旧固定 t-2 版本说明

生成时间：2026-11-15

## 背景

本目录下的 `SUPERSEDED_FIXED_T2_*` 文件是 Scheme A 的**旧版本**，使用：
- 固定 t-2 滞后（`obs_month = decision_month - 2`）
- PIT Vintage（as-of 2012-12-31）
- 阈值 Growth=0.025283 / Inflation=0.026927
- MIN_REGIME_SAMPLES = 12

## 已废弃原因

根据正式方法论调整，Scheme A 改用：
- **Real PIT As-of + Actual Release Date**
- MIN_REGIME_SAMPLES = 8
- 新阈值 Growth=0.030587 / Inflation=0.027382

因此所有旧固定 t-2 版本结果标记为 SUPERSEDED_FIXED_T2，仅供追溯。

## 正式结果（REAL_PIT_ASOF）

- `Scheme_A_Real_PIT_Calibration.csv`
- `Scheme_A_Real_PIT_Thresholds.csv`
- `Scheme_A_Real_PIT_Release_Date_Audit.csv`
- `Scheme_A_Real_PIT_Regime_Classification.csv`
- `Scheme_A_Real_PIT_Historical_Regime.csv`
- `Scheme_A_Real_PIT_Final_Sharpe.csv`
- `Scheme_A_Real_PIT_Top2_Frequency.csv`
- `Scheme_A_Real_PIT_Monthly_Allocation.csv`
- `Scheme_A_Real_PIT_Data_Lineage.xlsx`
- `Scheme_A_Real_PIT_Methodology.md`
- `Scheme_A_Real_PIT_Data_Audit.md`
- `Scheme_A_Real_PIT_Final_Validation.md`
"""
(PROJECT_ROOT / 'SUPERSEDED_FIXED_T2_NOTICE.md').write_text(notice, encoding='utf-8')
print('\n已生成 SUPERSEDED_FIXED_T2_NOTICE.md')
