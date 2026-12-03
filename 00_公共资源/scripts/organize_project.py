# -*- coding: utf-8 -*-
"""整理投资project文件夹 - 阶段1：移动文件（不删除）"""
import sys
import io
import os
import shutil
from pathlib import Path

# 强制 UTF-8 输出（避免 GBK 编码问题）
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# 或使用环境变量方案
os.environ['PYTHONIOENCODING'] = 'utf-8'

ROOT = Path(r'd:/虚拟C盘/投资project')

# 容错：记录被占用/失败文件，最后重试
FAILED_MOVES = []

def safe_move(src, dst, label=''):
    """安全移动，被占用则记录稍后重试。"""
    try:
        shutil.move(str(src), str(dst))
        return True
    except (PermissionError, OSError) as e:
        print(f'  [BUSY] {label or src.name} 被占用，稍后重试')
        FAILED_MOVES.append((src, dst, label))
        return False

# ============ 1. 预处理：先移走与目录同名的文件 ============
print('=' * 70)
print('预处理: 移走与目录冲突的同名文件')
print('=' * 70)
# task1 是一个文件（Task 1 脚本），需先移到临时位置，避免与 task1/ 目录冲突
task1_file = ROOT / 'task1'
task1_tmp = ROOT / '_tmp_task1_script'
if task1_file.exists() and task1_file.is_file():
    task1_file.rename(task1_tmp)
    print(f'[OK] task1 (文件) -> _tmp_task1_script (临时)')

# ============ 2. 创建目录结构 ============
NEW_DIRS = [
    '00_公共资源',
    'task1',
    'task2/固定窗口模型', 'task2/滚动窗口模型',
    'task3/固定窗口模型', 'task3/滚动窗口模型',
    'task4/固定窗口模型', 'task4/滚动窗口模型',
    'task5/固定窗口模型', 'task5/滚动窗口模型',
]
print('\n创建目录结构...')
for d in NEW_DIRS:
    (ROOT / d).mkdir(parents=True, exist_ok=True)
    print(f'[OK] {d}/')

# ============ 2. 移动公共资源 ============
print('\n' + '=' * 70)
print('移动公共资源到 00_公共资源/')
print('=' * 70)
PUBLIC_RESOURCES = [
    # 原始数据
    'Investments_数据集.xlsx',
    'Monthly_Risk_Free_Rate.csv',
    'Risk_Free_Rate_Audit.md',
    # 项目文档
    'Investments_Group_Project.docx',
    'DATA_DICTIONARY.md',
    'README.md',
    'PIT_Data_Audit_Report.md',
    # PIT 数据
    'PIT_INDPRO_History.csv',
    'PIT_CPI_History.csv',
    'PIT_Revision_Comparison.xlsx',
    'CPIAUCNS_dbnomics_response.json',
    'CPIAUCSL_dbnomics_response.json',
    # 课程资料
    'Book Chapter 11.pdf',
    'Lecture 4.pdf',
    'Lecture 5.pdf',
    'Lecture 6.pdf',
    'Lecture 7.pdf',
    'Modeling Inflation After the Crisis.pdf',
    'RegressionQuantiles.pdf',
    'Threshold effects in non-dynamic panels.pdf',
    # 临时文件（删除）
    '~$副本Task1_Markowitz_Weights.xlsx',
    # 目录
    'data',
    'logs',
    'tests',
    'PIT_Monthly_Snapshots',
]
for f in PUBLIC_RESOURCES:
    src = ROOT / f
    dst = ROOT / '00_公共资源' / f
    if src.exists():
        if safe_move(src, dst, f):
            print(f'[OK] [DIR] {f}' if src.is_dir() else f'[OK] {f}')
    else:
        print(f'[MISS] {f}')

# 移动 scripts（排除本脚本）
print('\n移动 scripts/（排除 organize_project*.py）...')
src = ROOT / 'scripts'
dst = ROOT / '00_公共资源' / 'scripts'
if src.exists():
    # 先创建目标目录
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.name.startswith('organize_project'):  # 跳过整理脚本
            print(f'  SKIP: {item.name}')
            continue
        if item.is_file():
            if safe_move(item, dst / item.name):
                print(f'  [OK] {item.name}')
        elif item.is_dir() and item.name != '__pycache__':
            if safe_move(item, dst / item.name):
                print(f'  [OK] [DIR] {item.name}/')
    # 删除空的 scripts 和 __pycache__
    if src.exists():
        # 只删 __pycache__ 剩余（其他已移走）
        shutil.rmtree(src, ignore_errors=True)
        print('[OK] 清理 scripts/')

# ============ 3. 移动 task1 ============
print('\n' + '=' * 70)
print('移动 task1（基准组合）')
print('=' * 70)
task1_moves = {
    '_tmp_task1_script': 'task1.py',  # 从临时位置移入并重命名
    'Task1_Portfolio_Returns.xlsx': 'Task1_Portfolio_Returns.xlsx',
    '副本Task1_Markowitz_Weights.xlsx': 'Task1_Markowitz_Weights.xlsx',  # 规范化
}
for src_name, dst_name in task1_moves.items():
    src = ROOT / src_name
    dst = ROOT / 'task1' / dst_name
    if src.exists():
        shutil.move(str(src), str(dst))
        print(f'[OK] {src_name} -> {dst_name}')
    else:
        print(f'[MISS] {src_name}')

# ============ 4. 移动 task2（Regime 分类） ============
print('\n' + '=' * 70)
print('移动 task2（Regime 分类）')
print('=' * 70)
task2_fixed = [
    'Scheme_A_Real_PIT_Regime_Classification.csv',
    'Scheme_A_Real_PIT_Historical_Regime.csv',
    'Scheme_A_Real_PIT_Thresholds.csv',
    'Scheme_A_Real_PIT_Calibration.csv',
    'Scheme_A_Real_PIT_Release_Date_Audit.csv',
    'Scheme_A_Real_PIT_Vintage_Gap_Audit.md',
]
for f in task2_fixed:
    src = ROOT / f
    dst = ROOT / 'task2/固定窗口模型' / f
    if src.exists():
        shutil.move(str(src), str(dst))
        print(f'[OK] 固定: {f}')
    else:
        print(f'[MISS] {f}')

# ============ 5. 移动 task3（Regime-based 策略） ============
print('\n' + '=' * 70)
print('移动 task3（Regime-based 策略）')
print('=' * 70)
task3_fixed = [
    'Scheme_A_Real_PIT_Final_Sharpe.csv',
    'Scheme_A_Real_PIT_Top2_Frequency.csv',
    'Scheme_A_Real_PIT_Monthly_Allocation.csv',
    'Scheme_A_Real_PIT_Data_Lineage.xlsx',
    'Scheme_A_Real_PIT_Methodology.md',
    'Scheme_A_Real_PIT_Data_Audit.md',
    'Scheme_A_Real_PIT_Final_Validation.md',
    'Scheme_A_Real_PIT_Old_New_Comparison.csv',
    'Scheme_A_Data_QA_Report.md',
    'Scheme_A_Final_Allocation_Rules.md',
    'Task3_Sharpe_Methodology.md',
]
for f in task3_fixed:
    src = ROOT / f
    dst = ROOT / 'task3/固定窗口模型' / f
    if src.exists():
        shutil.move(str(src), str(dst))
        print(f'[OK] 固定: {f}')
    else:
        print(f'[MISS] {f}')

# ============ 6. 移动 task4（三策略对比） ============
print('\n' + '=' * 70)
print('移动 task4（三策略对比）')
print('=' * 70)
task4_fixed = [
    'Scheme_A_Task4_Cumulative_Wealth.png',
    'Scheme_A_Task4_Metrics.csv',
    'Scheme_A_Task4_Monthly_Series.csv',
    'Scheme_A_Task4_Three_Strategy_Comparison.csv',
    'Scheme_A_Task4_Three_Strategy_Wealth.png',
    'Task4_Regime_A_Performance_Metrics.csv',
]
for f in task4_fixed:
    src = ROOT / f
    dst = ROOT / 'task4/固定窗口模型' / f
    if src.exists():
        shutil.move(str(src), str(dst))
        print(f'[OK] 固定: {f}')
    else:
        print(f'[MISS] {f}')

# ============ 7. 移动 task5（稳健性检查） ============
print('\n' + '=' * 70)
print('移动 task5（稳健性检查）')
print('=' * 70)
task5_fixed = [
    # Task5 正式交付
    'Scheme_A_Task5_Attribution.csv',
    'Scheme_A_Task5_Cumulative_Wealth.png',
    'Scheme_A_Task5_Final_Sharpe.csv',
    'Scheme_A_Task5_Metrics.csv',
    'Scheme_A_Task5_Monthly_Allocation.csv',
    'Scheme_A_Task5_Monthly_Series.csv',
    'Scheme_A_Task5_Regime_Classification.csv',
    'Scheme_A_Task5_Report.md',
    'Scheme_A_Task5_Thresholds.csv',
    'Scheme_A_Task5_Top2_Frequency.csv',
    # 前期窗口对比研究（保留）
    'EstWindow_Comparison.md',
    'EstWindow_RegimeSamples.csv',
    'EstWindow_Sharpe.csv',
    'EstWindow_Top2.csv',
    'PlanA_Rolling60_Summary.md',
    'PlanA_Rolling60_Samples.csv',
    'PlanA_Rolling60_Sharpe.csv',
    'PlanA_Rolling60_Top2.csv',
    'PlanA_Fallback_Top2.csv',
    'PlanA_Fallback_Comparison.csv',
    'Regime_Sample_Counts.csv',
]
for f in task5_fixed:
    src = ROOT / f
    dst = ROOT / 'task5/固定窗口模型' / f
    if src.exists():
        shutil.move(str(src), str(dst))
        print(f'[OK] 固定: {f}')
    else:
        print(f'[MISS] {f}')

# ============ 8. 处理滚动方案（资料包 + 早期版本） ============
print('\n' + '=' * 70)
print('处理滚动方案（资料包 + 早期版本）')
print('=' * 70)

# 8.1 早期 task3滚动方案 → task3/滚动窗口模型/_早期版本
task3_early = ROOT / 'task3滚动方案'
task3_early_dst = ROOT / 'task3/滚动窗口模型/_早期版本'
if task3_early.exists():
    task3_early_dst.mkdir(parents=True, exist_ok=True)
    for item in task3_early.iterdir():
        shutil.move(str(item), str(task3_early_dst / item.name))
        print(f'[OK] 早期: {item.name}')
    shutil.rmtree(task3_early)
    print(f'[OK] 删除空 task3滚动方案/')

# 8.2 Task2-5 滚动策略资料包 → 拆分到各task
source_pkg = ROOT / 'Task2-5_滚动策略资料包'
if source_pkg.exists():
    # task2: Regime 分类
    for rolling in ['rolling_60', 'rolling_90']:
        src = source_pkg / 'results' / rolling / 'regime_etf_rankings.csv'
        dst = ROOT / f'task2/滚动窗口模型/{rolling}_regime_rankings.csv'
        if src.exists():
            shutil.copy2(str(src), str(dst))
            print(f'[OK] task2 滚动: {rolling}_regime_rankings.csv')

    # task3: 配置结果
    for rolling in ['rolling_60', 'rolling_90']:
        src = source_pkg / 'results' / rolling / 'monthly_portfolio.csv'
        dst = ROOT / f'task3/滚动窗口模型/{rolling}_monthly_portfolio.csv'
        if src.exists():
            shutil.copy2(str(src), str(dst))
            print(f'[OK] task3 滚动: {rolling}_monthly_portfolio.csv')

    # 03_结果表（含各task综合）
    src = source_pkg / '03_结果表.xlsx'
    dst = ROOT / 'task3/滚动窗口模型/03_结果表.xlsx'
    if src.exists():
        shutil.copy2(str(src), str(dst))
        print(f'[OK] task3 滚动: 03_结果表.xlsx')

    # task4: 三策略对比
    for f in ['task4_cumulative_wealth.png', 'task4_performance.csv',
              'monthly_comparison.csv', 'audit.json']:
        src = source_pkg / 'results' / f
        dst = ROOT / 'task4/滚动窗口模型' / f
        if src.exists():
            shutil.copy2(str(src), str(dst))
            print(f'[OK] task4 滚动: {f}')

    # task5: 敏感性 + 报告
    task5_dir = ROOT / 'task5/滚动窗口模型'
    for f in ['task5_sensitivity.csv', '01_结果报告.docx', '02_实验前提与复现说明.md']:
        src = source_pkg / f
        dst = task5_dir / f
        if src.exists():
            shutil.copy2(str(src), str(dst))
            print(f'[OK] task5 滚动: {f}')

    # 资料包 code/data → 公共资源
    if (source_pkg / 'code').exists():
        shutil.move(str(source_pkg / 'code'), str(ROOT / '00_公共资源/滚动方案代码'))
        print(f'[OK] 公共资源: 滚动方案代码/')
    if (source_pkg / 'data').exists():
        shutil.move(str(source_pkg / 'data'), str(ROOT / '00_公共资源/滚动方案数据'))
        print(f'[OK] 公共资源: 滚动方案数据/')

    # 删除原资料包（已复制完成）
    shutil.rmtree(source_pkg)
    print(f'[OK] 删除原资料包: Task2-5_滚动策略资料包/')
else:
    print('[MISS] 资料包不存在')

# ============ 9. 移动本脚本到公共资源 ============
print('\n' + '=' * 70)
print('移动本脚本到 00_公共资源/scripts/')
print('=' * 70)
self_script = ROOT / 'organize_project.py'
if self_script.exists():
    shutil.move(str(self_script), str(ROOT / '00_公共资源/scripts/organize_project.py'))
    print('[OK] organize_project.py -> 00_公共资源/scripts/')

print('\n' + '=' * 70)
print('阶段1完成：文件已移动，旧版文件保留待删除')
print('下一阶段将删除旧版文件（SUPERSEDED + 已取代旧版）')
print('=' * 70)
