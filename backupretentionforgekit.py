"""BackupRetentionForgeKit - GFS backup retention policy toolkit.

Zero-dependency, standard library only.

A GFS (Grandfather-Father-Son) policy keeps, for each of the most recent
N periods that actually contain a backup, the newest backup of that period:

* daily   - one per calendar day
* weekly  - one per ISO week
* monthly - one per calendar month
* yearly  - one per calendar year

A backup kept by any tier is retained; everything else is deletable.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

__version__ = "1.0.0"
__all__ = [
    "RetentionPolicy", "RetentionResult", "parse_date", "parse_policy",
    "evaluate", "stats", "simulate", "format_report", "main",
]

_TIERS = ("daily", "weekly", "monthly", "yearly")


def parse_date(value):
    """Coerce a date/datetime/'YYYY-MM-DD' (or ISO datetime) string to date."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
        except ValueError:
            raise ValueError(f"invalid date: {value!r}") from None
    raise TypeError(f"unsupported date type: {type(value).__name__}")


@dataclass(frozen=True)
class RetentionPolicy:
    """How many backups to keep per GFS tier (0 disables a tier)."""

    daily: int = 7
    weekly: int = 4
    monthly: int = 6
    yearly: int = 2
    keep_last: int = 0  # always keep this many newest backups overall

    def __post_init__(self):
        for name in _TIERS + ("keep_last",):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an int")
            if value < 0:
                raise ValueError(f"{name} must be >= 0")

    @property
    def total_slots(self):
        """Upper bound on retained backups (tiers may overlap)."""
        return self.daily + self.weekly + self.monthly + self.yearly + self.keep_last

    def to_dict(self):
        return {name: getattr(self, name) for name in _TIERS + ("keep_last",)}


_POLICY_TOKEN = re.compile(r"^(\d+)\s*([dwmy])$", re.IGNORECASE)
_TIER_BY_LETTER = {"d": "daily", "w": "weekly", "m": "monthly", "y": "yearly"}


def parse_policy(text):
    """Parse '7d,4w,6m,2y' or 'daily=7,weekly=4' into a RetentionPolicy.

    Unspecified tiers default to 0 in this compact form.
    """
    if isinstance(text, RetentionPolicy):
        return text
    values = {name: 0 for name in _TIERS}
    values["keep_last"] = 0
    for raw in str(text).split(","):
        token = raw.strip()
        if not token:
            continue
        if "=" in token:
            key, _, num = token.partition("=")
            key = key.strip().lower()
            if key not in values:
                raise ValueError(f"unknown policy tier: {key!r}")
            values[key] = int(num.strip())
            continue
        match = _POLICY_TOKEN.match(token)
        if not match:
            raise ValueError(f"invalid policy token: {token!r}")
        values[_TIER_BY_LETTER[match.group(2).lower()]] = int(match.group(1))
    return RetentionPolicy(**values)


def _bucket_key(tier, day):
    if tier == "daily":
        return (day.year, day.month, day.day)
    if tier == "weekly":
        iso = day.isocalendar()  # (ISO year, ISO week, weekday)
        return (iso[0], iso[1])
    if tier == "monthly":
        return (day.year, day.month)
    return (day.year,)  # yearly


@dataclass
class RetentionResult:
    keep: list = field(default_factory=list)    # list[date], ascending
    delete: list = field(default_factory=list)  # list[date], ascending
    reasons: dict = field(default_factory=dict)  # date -> tuple[str, ...]
    policy: RetentionPolicy = field(default_factory=RetentionPolicy)

    def to_dict(self):
        return {
            "policy": self.policy.to_dict(),
            "keep": [d.isoformat() for d in self.keep],
            "delete": [d.isoformat() for d in self.delete],
            "reasons": {d.isoformat(): list(r) for d, r in sorted(self.reasons.items())},
            "stats": stats(self),
        }


def evaluate(backups, policy=None):
    """Split backup dates into keep/delete sets under a GFS policy.

    Duplicate dates collapse to one. For each tier, the newest backup in
    each of the most recent ``policy.<tier>`` non-empty periods is kept.
    """
    policy = parse_policy(policy) if isinstance(policy, str) else (policy or RetentionPolicy())
    days = sorted({parse_date(b) for b in backups})
    reasons = {}

    def mark(day, label):
        reasons.setdefault(day, [])
        if label not in reasons[day]:
            reasons[day].append(label)

    for tier in _TIERS:
        limit = getattr(policy, tier)
        if limit == 0:
            continue
        newest_in_bucket = {}
        for day in days:  # ascending, so later writes win
            newest_in_bucket[_bucket_key(tier, day)] = day
        # Most recent `limit` buckets, ordered by their newest backup.
        chosen = sorted(newest_in_bucket.values(), reverse=True)[:limit]
        for day in chosen:
            mark(day, tier)

    if policy.keep_last:
        for day in days[-policy.keep_last:]:
            mark(day, "keep_last")

    keep = [d for d in days if d in reasons]
    delete = [d for d in days if d not in reasons]
    return RetentionResult(
        keep=keep, delete=delete,
        reasons={d: tuple(reasons[d]) for d in keep}, policy=policy,
    )


def stats(result_or_dates, delete=None):
    """Retention statistics: counts, span and tier breakdown.

    Accepts a RetentionResult, or a keep-list plus optional delete-list.
    """
    if isinstance(result_or_dates, RetentionResult):
        keep, delete, reasons = result_or_dates.keep, result_or_dates.delete, result_or_dates.reasons
    else:
        keep = sorted({parse_date(d) for d in result_or_dates})
        delete = sorted({parse_date(d) for d in (delete or [])})
        reasons = {}
    total = len(keep) + len(delete)
    gaps = [(b - a).days for a, b in zip(keep, keep[1:])]
    tier_counts = {}
    for labels in reasons.values():
        for label in labels:
            tier_counts[label] = tier_counts.get(label, 0) + 1
    return {
        "total": total,
        "kept": len(keep),
        "deleted": len(delete),
        "keep_ratio": round(len(keep) / total, 4) if total else 0.0,
        "oldest_kept": keep[0].isoformat() if keep else None,
        "newest_kept": keep[-1].isoformat() if keep else None,
        "span_days": (keep[-1] - keep[0]).days if len(keep) > 1 else 0,
        "max_gap_days": max(gaps) if gaps else 0,
        "avg_gap_days": round(sum(gaps) / len(gaps), 2) if gaps else 0.0,
        "tier_counts": tier_counts,
    }


def simulate(start, days, policy=None, interval_days=1, skip_weekdays=()):
    """Simulate taking a backup every ``interval_days`` and pruning daily.

    Returns a dict with the final kept/deleted sets (over every backup ever
    taken), the peak number stored at once, and a per-step timeline of
    (date, kept_count). ``skip_weekdays`` uses Monday=0 .. Sunday=6.
    """
    if days < 0:
        raise ValueError("days must be >= 0")
    if interval_days < 1:
        raise ValueError("interval_days must be >= 1")
    policy = parse_policy(policy) if isinstance(policy, str) else (policy or RetentionPolicy())
    first = parse_date(start)
    skip = set(skip_weekdays)
    stored, taken, timeline, peak = [], [], [], 0
    for offset in range(days):
        if offset % interval_days:
            continue
        day = first + timedelta(days=offset)
        if day.weekday() in skip:
            continue
        taken.append(day)
        stored = evaluate(stored + [day], policy).keep
        peak = max(peak, len(stored))
        timeline.append((day.isoformat(), len(stored)))
    final = evaluate(taken, policy)
    return {
        "policy": policy.to_dict(),
        "start": first.isoformat(),
        "days": days,
        "taken": len(taken),
        "keep": [d.isoformat() for d in stored],
        "delete": [d.isoformat() for d in taken if d not in set(stored)],
        "peak_stored": peak,
        "final_kept": len(stored),
        "span_days": (stored[-1] - stored[0]).days if len(stored) > 1 else 0,
        "timeline": timeline,
        "matches_one_shot": stored == final.keep,
    }


def format_report(result):
    """Human-readable keep/delete report for a RetentionResult."""
    info = stats(result)
    lines = [
        f"Policy: daily={result.policy.daily} weekly={result.policy.weekly} "
        f"monthly={result.policy.monthly} yearly={result.policy.yearly} "
        f"keep_last={result.policy.keep_last}",
        f"Total {info['total']}  keep {info['kept']}  delete {info['deleted']}  "
        f"span {info['span_days']}d  max gap {info['max_gap_days']}d",
        "KEEP:",
    ]
    lines += [f"  {d.isoformat()}  ({', '.join(result.reasons[d])})" for d in result.keep]
    lines.append("DELETE:")
    lines += [f"  {d.isoformat()}" for d in result.delete]
    return "\n".join(lines)


def _policy_from_args(args):
    if getattr(args, "policy", None):
        return parse_policy(args.policy)
    return RetentionPolicy(daily=args.daily, weekly=args.weekly,
                           monthly=args.monthly, yearly=args.yearly,
                           keep_last=args.keep_last)


def _add_policy_args(parser):
    parser.add_argument("--policy", help="compact policy, e.g. 7d,4w,6m,2y")
    parser.add_argument("--daily", type=int, default=7)
    parser.add_argument("--weekly", type=int, default=4)
    parser.add_argument("--monthly", type=int, default=6)
    parser.add_argument("--yearly", type=int, default=2)
    parser.add_argument("--keep-last", type=int, default=0)
    parser.add_argument("--json", action="store_true", help="emit JSON")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="backupretentionforgekit",
        description="GFS backup retention: decide which backups to keep or delete.")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_eval = sub.add_parser("evaluate", help="split backup dates into keep/delete")
    p_eval.add_argument("dates", nargs="*", help="backup dates YYYY-MM-DD")
    p_eval.add_argument("--file", help="file with one backup date per line (# comments ok)")
    _add_policy_args(p_eval)

    p_sim = sub.add_parser("simulate", help="simulate daily backups + pruning")
    p_sim.add_argument("--start", required=True, help="first backup date YYYY-MM-DD")
    p_sim.add_argument("--days", type=int, default=365)
    p_sim.add_argument("--interval-days", type=int, default=1)
    _add_policy_args(p_sim)

    args = parser.parse_args(argv)
    try:
        policy = _policy_from_args(args)
        if args.command == "evaluate":
            dates = list(args.dates)
            if args.file:
                with open(args.file, encoding="utf-8") as handle:
                    dates += [line.split("#")[0].strip() for line in handle
                              if line.split("#")[0].strip()]
            if not dates:
                parser.error("evaluate needs dates or --file")
            result = evaluate(dates, policy)
            print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2)
                  if args.json else format_report(result))
        else:
            outcome = simulate(args.start, args.days, policy,
                               interval_days=args.interval_days)
            if args.json:
                print(json.dumps(outcome, ensure_ascii=False, indent=2))
            else:
                print(f"Simulated {outcome['taken']} backups over {outcome['days']} days; "
                      f"peak stored {outcome['peak_stored']}, final kept "
                      f"{outcome['final_kept']}, span {outcome['span_days']}d")
                print("KEEP:")
                print("\n".join(f"  {d}" for d in outcome["keep"]))
    except (ValueError, TypeError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
