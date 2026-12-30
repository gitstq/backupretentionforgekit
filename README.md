# BackupRetentionForgeKit

[简体中文](README.md) | [繁體中文](README.zh-TW.md) | [English](README.en.md)

零依赖 Python 3 备份保留策略工具：用 GFS（日/周/月/年）策略判定哪些备份保留、哪些可删除，并可模拟策略长期运行的存储占用。

## 功能

- GFS 四级保留：最近 N 个有备份的日 / ISO 周 / 月 / 年，各保留该周期最新一份
- 给定备份日期列表，一次算出保留集、删除集与每份保留原因（命中哪一级）
- 统计：保留份数、保留率、覆盖跨度、最大/平均间隔、各级命中数
- 策略模拟：模拟逐日备份并逐日修剪，得到峰值存储份数与最终保留集
- 紧凑策略语法 `7d,4w,6m,2y` 或 `daily=7,weekly=4`；可选 `keep_last`
- 命令行工具，支持文本报告与 JSON 输出、从文件读取日期列表
- 仅标准库，单文件模块，可直接拷入任何项目

## 安装

无需安装，克隆后直接使用（Python ≥ 3.9）：

```bash
git clone <repo-url> && cd backupretentionforgekit
python3 -m backupretentionforgekit --help
```

## 用法

```bash
# 判定一组备份日期
python3 -m backupretentionforgekit evaluate --policy 7d,4w,6m,2y \
  2026-12-01 2026-12-15 2026-12-29 2026-12-30

# 从文件读取（一行一个日期，# 为注释），输出 JSON
python3 -m backupretentionforgekit evaluate --file backups.txt --json

# 模拟 3 年逐日备份的存储占用
python3 -m backupretentionforgekit simulate --start 2024-01-01 --days 1095
```

## 示例

```python
from backupretentionforgekit import RetentionPolicy, evaluate, simulate, stats

policy = RetentionPolicy(daily=7, weekly=4, monthly=6, yearly=2)
result = evaluate(["2026-11-30", "2026-12-29", "2026-12-30"], policy)
print(result.keep)     # 保留的日期
print(result.delete)   # 可删除的日期
print(result.reasons)  # 每份保留命中的级别
print(stats(result))   # 份数 / 跨度 / 间隔统计

sim = simulate("2024-01-01", 1095, policy)
print(sim["peak_stored"], sim["final_kept"], sim["span_days"])
```

## API

| 函数 | 说明 |
| --- | --- |
| `RetentionPolicy(daily=7, weekly=4, monthly=6, yearly=2, keep_last=0)` | 策略对象，0 表示禁用该级 |
| `parse_policy("7d,4w,6m,2y")` | 解析紧凑策略字符串 |
| `parse_date(value)` | 字符串/datetime 转 `date` |
| `evaluate(backups, policy)` | 返回 `RetentionResult(keep, delete, reasons, policy)` |
| `stats(result)` | 保留份数、跨度、间隔、各级命中统计 |
| `simulate(start, days, policy, interval_days=1, skip_weekdays=())` | 逐日备份+修剪模拟 |
| `format_report(result)` | 人类可读的保留/删除报告 |

说明：每一级只统计「有备份的周期」——某月没有备份就不占月级名额；同一份备份可同时命中多级，只保留一份。

## 测试

```bash
python3 -m unittest discover -s tests -v   # 35 个测试
```

## 许可

MIT，见 [LICENSE](LICENSE)。
