# Investment Project — PIT 数据系统

本系统为投资组合项目（Macroeconomic Regimes and Portfolio Allocation）构建 **Point-in-Time（PIT）宏观数据**，覆盖 2005–2025 完整观察期与 2013–2025 每月决策日，支持 Task 2–3 的 Regime 识别与资产配置。

## 目录结构

```
D:\虚拟C盘\投资project\
├── Investments_数据集.xlsx        # 原始数据集（只读，未修改）
├── Investments_Group_Project.docx # 原始 Project Brief（只读）
├── PIT_Data_Audit_Report.md       # 完整数据审计报告
├── DATA_DICTIONARY.md             # 字段字典
├── README.md                      # 本文件
├── PIT_INDPRO_History.csv         # INDPRO 完整历史 Vintage 数据
├── PIT_CPI_History.csv            # CPIAUCSL 完整历史 Vintage 数据
├── PIT_Revision_Comparison.xlsx   # Original/First/AsOf/Latest 对比 + 统计 + 分类敏感性
├── PIT_Monthly_Snapshots\         # 156 个决策日快照（2013-01-31 至 2025-12-31）
│   ├── asof_YYYY-MM-DD.csv
│   └── PIT_Monthly_Snapshots.csv  # 汇总
├── scripts\
│   ├── pit_pipeline.py            # PIT 管道（下载+构建+查询）
│   ├── build_audit_outputs.py     # 审计输出（修订对比/交叉验证/Excel）
│   └── test_pit_pipeline.py       # 自动化测试（14 项）
├── data\
│   ├── PIT\pit_store.parquet      # Append-only 主存储
│   ├── PIT\PIT_Revision_Comparison.csv
│   ├── raw\ALFRED\{INDPRO,CPIAUCSL,CPIAUCNS}\  # 原始不可变响应缓存
│   ├── raw\PHILLYFED\             # 费城联储原始文件（交叉验证）
│   └── legacy\                    # 旧阶段成果（只读迁移复用）
└── logs\                          # 日志、清单、构建摘要、As-of测试
```

## 数据下载方法

ALFRED 免密端点（无需 API Key）：

```
https://alfred.stlouisfed.org/graph/alfredgraph.csv?id=INDPRO&vintage_date=2015-02-28&cosd=2004-01-01&coed=2026-10-31
```

`vintage_date` 语义：返回该日数据库中可见的版本（等价 FRED API `realtime_start/end`）。

主序列：`INDPRO`（工业总产值指数，SA）、`CPIAUCSL`（CPI 全城市，SA）。`CPIAUCNS`（NSA）仅作口径对照，不混入主数据。

## Pipeline 使用方法

```powershell
cd D:\虚拟C盘\投资project

# 1) 断点续传下载全部月末 vintage（含旧缓存复用，不重复下载）
python scripts\pit_pipeline.py download

# 2) 重建 PIT 存储、历史 CSV 与 156 个决策日快照
python scripts\pit_pipeline.py build

# 3) 生成审计 Excel 与交叉验证（网络不可用时 Treasury 部分如实记录失败）
python scripts\build_audit_outputs.py

# 4) 运行 14 项自动化测试
python scripts\test_pit_pipeline.py
```

`download` + `build` 也可用 `python scripts\pit_pipeline.py all`。

## Python 环境

依赖：`pandas`, `numpy`, `requests`, `openpyxl`, `pyarrow`（parquet）。

```powershell
pip install pandas numpy requests openpyxl pyarrow
```

## 关键设计

- **Append-only**：新 vintage 不覆盖旧值；同一 (series, obs_date, vintage_date) 无重复。
- **不可变原始缓存**：`data/raw/ALFRED/<series>/<vintage>.csv` 原子写入，已存在则复用。
- **同 vintage YoY**：`get_yoy` 在单一完整 vintage 内用 `value/value(t-12)-1`，不拼接不同版本。
- **未来屏蔽**：`get` 只返回 `vintage_date <= asof`；永久缺失不插值、不回填旧值。
- **官方 release_date**：ALFRED 不提供，留空并用 `first_seen_vintage_date` 作为上界。
- **2025 停摆**：CPI 2025-10 永久缺失（不插值）；INDPRO 2025-09 延迟、10-12 月 2026-01 补发，均按实际可见日期处理。

## 验证摘要

- 14 项自动化测试全部通过（覆盖观察完整性、vintage 完整性、无重复、未来屏蔽、同 vintage YoY、永久缺失、修订、Release 不伪造、决策快照）。
- 原 Excel 与 ALFRED 最新值逐月一致（差值浮点级），确认原 Excel = 最终修订值。
- INDPRO YoY 修订：2013–2025 平均绝对差 **1.192pp**（最大 3.515pp）。
- CPI YoY 修订：2013–2025 平均绝对差 **0.026pp**（最大 0.126pp），可忽略。
- Regime 分类敏感性（TEST_ONLY，固定 2005–2012 中位数阈值）：首发布 vs 最终导致 **23/155≈15%** 回测月份四 Regime 翻转。

## 已知限制

1. ALFRED 无官方精确发布日期 → 用 `first_seen_vintage_date` 上界。
2. 月末快照无法捕捉同月内出现又撤销的修订。
3. 1M Treasury 的 PIT 完整版本在审计时段因网络不可用未能下载（已记录，未伪造）。
4. ETF Adjusted Close 为追溯调整价，非严格时点价；如需严格总收益应重建分红再投资。

详细结论见 `PIT_Data_Audit_Report.md`。
