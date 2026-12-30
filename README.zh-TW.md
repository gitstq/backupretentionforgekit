# BackupRetentionForgeKit

[简体中文](README.md) | [繁體中文](README.zh-TW.md) | [English](README.en.md)

零相依 Python 3 備份保留策略工具：以 GFS（日/週/月/年）策略判定哪些備份保留、哪些可刪除，並可模擬策略長期運行的儲存占用。

## 功能

- GFS 四級保留：最近 N 個有備份的日 / ISO 週 / 月 / 年，各保留該週期最新一份
- 給定備份日期清單，一次算出保留集、刪除集與每份保留原因（命中哪一級）
- 統計：保留份數、保留率、覆蓋跨度、最大/平均間隔、各級命中數
- 策略模擬：模擬逐日備份並逐日修剪，得到峰值儲存份數與最終保留集
- 緊湊策略語法 `7d,4w,6m,2y` 或 `daily=7,weekly=4`；可選 `keep_last`
- 命令列工具，支援文字報告與 JSON 輸出、從檔案讀取日期清單
- 僅標準函式庫，單檔案模組，可直接拷入任何專案

## 安裝

無需安裝，複製後直接使用（Python ≥ 3.9）：

```bash
git clone <repo-url> && cd backupretentionforgekit
python3 -m backupretentionforgekit --help
```

## 用法

```bash
# 判定一組備份日期
python3 -m backupretentionforgekit evaluate --policy 7d,4w,6m,2y \
  2026-12-01 2026-12-15 2026-12-29 2026-12-30

# 從檔案讀取（一行一個日期，# 為註解），輸出 JSON
python3 -m backupretentionforgekit evaluate --file backups.txt --json

# 模擬 3 年逐日備份的儲存占用
python3 -m backupretentionforgekit simulate --start 2024-01-01 --days 1095
```

## 範例

```python
from backupretentionforgekit import RetentionPolicy, evaluate, simulate, stats

policy = RetentionPolicy(daily=7, weekly=4, monthly=6, yearly=2)
result = evaluate(["2026-11-30", "2026-12-29", "2026-12-30"], policy)
print(result.keep)     # 保留的日期
print(result.delete)   # 可刪除的日期
print(result.reasons)  # 每份保留命中的級別
print(stats(result))   # 份數 / 跨度 / 間隔統計

sim = simulate("2024-01-01", 1095, policy)
print(sim["peak_stored"], sim["final_kept"], sim["span_days"])
```

## API

| 函式 | 說明 |
| --- | --- |
| `RetentionPolicy(daily=7, weekly=4, monthly=6, yearly=2, keep_last=0)` | 策略物件，0 表示停用該級 |
| `parse_policy("7d,4w,6m,2y")` | 解析緊湊策略字串 |
| `parse_date(value)` | 字串/datetime 轉 `date` |
| `evaluate(backups, policy)` | 回傳 `RetentionResult(keep, delete, reasons, policy)` |
| `stats(result)` | 保留份數、跨度、間隔、各級命中統計 |
| `simulate(start, days, policy, interval_days=1, skip_weekdays=())` | 逐日備份+修剪模擬 |
| `format_report(result)` | 人類可讀的保留/刪除報告 |

說明：每一級只統計「有備份的週期」——某月沒有備份就不占月級名額；同一份備份可同時命中多級，只保留一份。

## 測試

```bash
python3 -m unittest discover -s tests -v   # 35 個測試
```

## 授權

MIT，見 [LICENSE](LICENSE)。
