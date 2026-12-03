# -*- coding: utf-8 -*-
"""整理投资project文件夹 - 阶段2：删除旧版（SUPERSEDED + 已被取代的旧版）"""
import shutil
from pathlib import Path

ROOT = Path(r'd:/虚拟C盘/投资project')

# ============ 收集待删除文件清单 ============
print('=' * 70)
print('阶段2: 删除旧版文件')
print('=' * 70)

old_files = []

# 1. SUPERSEDED 前缀文件（明确标记为已取代）
old_files.extend(sorted(ROOT.glob('SUPERSEDED_*.md')))
old_files.extend(sorted(ROOT.glob('SUPERSEDED_*.csv')))

# 2. Latest Vintage 旧版（无前缀，已被 Real PIT As-of 取代）
old_files.extend([
    ROOT / 'Scheme_A_Final_Sharpe.csv',        # Latest Vintage 版
    ROOT / 'Scheme_A_Monthly_Allocation.csv',  # Latest Vintage 版
])

# 3. Fixed t-2 旧版（Scheme_A_PIT_* 已被 Real PIT As-of 取代）
old_files.extend(sorted(ROOT.glob('Scheme_A_PIT_*.md')))
old_files.extend(sorted(ROOT.glob('Scheme_A_PIT_*.csv')))
old_files.extend(sorted(ROOT.glob('Scheme_A_PIT_*.xlsx')))

# 过滤掉不存在的
old_files = [f for f in old_files if f.exists() and f.is_file()]

print(f'\n待删除文件数: {len(old_files)}\n')

# 按类别分组显示
categories = {
    'SUPERSEDED 前缀（明确标记已取代）': [f for f in old_files if f.name.startswith('SUPERSEDED_')],
    'Latest Vintage 旧版（已被 Real PIT 取代）': [
        f for f in old_files 
        if not f.name.startswith('SUPERSEDED_') and not f.name.startswith('Scheme_A_PIT_')
    ],
    'Fixed t-2 旧版（Scheme_A_PIT_*）': [f for f in old_files if f.name.startswith('Scheme_A_PIT_')],
}

total_size = 0
for category, files in categories.items():
    print(f'\n【{category}】- {len(files)} 个文件')
    for f in files:
        size = f.stat().st_size
        total_size += size
        print(f'  {f.name} ({size:,} bytes)')

print(f'\n总计: {len(old_files)} 个文件, {total_size:,} bytes ({total_size/1024:.1f} KB)')

# ============ 执行删除 ============
print('\n' + '=' * 70)
print('执行删除...')
print('=' * 70)

deleted_count = 0
for f in old_files:
    try:
        f.unlink()
        deleted_count += 1
    except Exception as e:
        print(f'✗ 删除失败: {f.name} - {e}')

print(f'\n✓ 已删除 {deleted_count}/{len(old_files)} 个文件')

# 验证根目录
print('\n' + '=' * 70)
print('验证：根目录最终结构')
print('=' * 70)
root_items = sorted([f.name for f in ROOT.iterdir()])
print(f'\n根目录残留 {len(root_items)} 项:')
for item in root_items:
    print(f'  {item}')

expected = {'00_公共资源', 'task1', 'task2', 'task3', 'task4', 'task5', 
            'organize_project_delete.py', 'organize_project_stage2.py'}
unexpected = [item for item in root_items if item not in expected]
if unexpected:
    print(f'\n⚠ 根目录有未预期的残留项: {unexpected}')
else:
    print('\n✓ 根目录已清空（仅保留 task1-5 和 00_公共资源）')
