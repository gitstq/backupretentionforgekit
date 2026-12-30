# BackupRetentionForgeKit

[简体中文](README.md) | [繁體中文](README.zh-TW.md) | [English](README.en.md)

A zero-dependency Python 3 backup-retention toolkit: decide which backups to
keep or delete under a GFS (daily/weekly/monthly/yearly) policy, and simulate
how much storage a policy uses over time.

## Features

- Four GFS tiers: keep the newest backup of each of the most recent N
  non-empty days / ISO weeks / months / years
- Given a list of backup dates, compute the keep set, delete set, and the
  reason (which tier) each kept backup matched
- Statistics: kept count, keep ratio, coverage span, max/average gap,
  per-tier hit counts
- Policy simulation: simulate daily backups with daily pruning to get the
  peak number stored and the final kept set
- Compact policy syntax `7d,4w,6m,2y` or `daily=7,weekly=4`, plus `keep_last`
- CLI with text report or JSON output; read dates from a file
- Standard library only, single-module, drop it into any project

## Installation

No installation needed (Python ≥ 3.9):

```bash
git clone <repo-url> && cd backupretentionforgekit
python3 -m backupretentionforgekit --help
```

## Usage

```bash
# Evaluate a set of backup dates
python3 -m backupretentionforgekit evaluate --policy 7d,4w,6m,2y \
  2026-12-01 2026-12-15 2026-12-29 2026-12-30

# Read dates from a file (one per line, # comments), emit JSON
python3 -m backupretentionforgekit evaluate --file backups.txt --json

# Simulate 3 years of daily backups
python3 -m backupretentionforgekit simulate --start 2024-01-01 --days 1095
```

## Example

```python
from backupretentionforgekit import RetentionPolicy, evaluate, simulate, stats

policy = RetentionPolicy(daily=7, weekly=4, monthly=6, yearly=2)
result = evaluate(["2026-11-30", "2026-12-29", "2026-12-30"], policy)
print(result.keep)     # dates to keep
print(result.delete)   # dates safe to delete
print(result.reasons)  # tier(s) each kept backup matched
print(stats(result))   # counts / span / gap statistics

sim = simulate("2024-01-01", 1095, policy)
print(sim["peak_stored"], sim["final_kept"], sim["span_days"])
```

## API

| Function | Description |
| --- | --- |
| `RetentionPolicy(daily=7, weekly=4, monthly=6, yearly=2, keep_last=0)` | Policy object; 0 disables a tier |
| `parse_policy("7d,4w,6m,2y")` | Parse a compact policy string |
| `parse_date(value)` | Coerce a string/datetime to `date` |
| `evaluate(backups, policy)` | Return `RetentionResult(keep, delete, reasons, policy)` |
| `stats(result)` | Kept count, span, gaps, per-tier hits |
| `simulate(start, days, policy, interval_days=1, skip_weekdays=())` | Daily backup + pruning simulation |
| `format_report(result)` | Human-readable keep/delete report |

Note: each tier counts only periods that actually contain a backup — a month
with no backup does not consume a monthly slot. One backup may match several
tiers but is stored once.

## Tests

```bash
python3 -m unittest discover -s tests -v   # 35 tests
```

## License

MIT, see [LICENSE](LICENSE).
