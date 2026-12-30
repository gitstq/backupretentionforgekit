import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backupretentionforgekit import (  # noqa: E402
    RetentionPolicy, evaluate, format_report, main, parse_date,
    parse_policy, simulate, stats,
)


def daily_range(start, count):
    return [start + timedelta(days=i) for i in range(count)]


class TestParseDate(unittest.TestCase):
    def test_iso_string(self):
        self.assertEqual(parse_date("2026-12-30"), date(2026, 12, 30))

    def test_datetime_string(self):
        self.assertEqual(parse_date("2026-12-30T23:59:00"), date(2026, 12, 30))

    def test_date_and_datetime_objects(self):
        self.assertEqual(parse_date(date(2026, 1, 2)), date(2026, 1, 2))
        self.assertEqual(parse_date(datetime(2026, 1, 2, 3, 4)), date(2026, 1, 2))

    def test_invalid_raises(self):
        with self.assertRaises(ValueError):
            parse_date("30/12/2026")
        with self.assertRaises(TypeError):
            parse_date(20261230)


class TestPolicy(unittest.TestCase):
    def test_defaults(self):
        p = RetentionPolicy()
        self.assertEqual((p.daily, p.weekly, p.monthly, p.yearly), (7, 4, 6, 2))
        self.assertEqual(p.total_slots, 19)

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            RetentionPolicy(daily=-1)

    def test_non_int_rejected(self):
        with self.assertRaises(TypeError):
            RetentionPolicy(weekly=1.5)
        with self.assertRaises(TypeError):
            RetentionPolicy(monthly=True)

    def test_parse_compact(self):
        p = parse_policy("7d,4w,6m,2y")
        self.assertEqual(p, RetentionPolicy(7, 4, 6, 2))

    def test_parse_key_value(self):
        p = parse_policy("daily=3, keep_last=1")
        self.assertEqual((p.daily, p.weekly, p.keep_last), (3, 0, 1))

    def test_parse_invalid(self):
        with self.assertRaises(ValueError):
            parse_policy("7x")
        with self.assertRaises(ValueError):
            parse_policy("hourly=3")


class TestEvaluate(unittest.TestCase):
    def test_daily_only(self):
        days = daily_range(date(2026, 1, 1), 10)
        r = evaluate(days, RetentionPolicy(daily=3, weekly=0, monthly=0, yearly=0))
        self.assertEqual(r.keep, days[-3:])
        self.assertEqual(r.delete, days[:-3])

    def test_empty_input(self):
        r = evaluate([], RetentionPolicy())
        self.assertEqual((r.keep, r.delete), ([], []))

    def test_duplicates_collapse_and_unsorted(self):
        r = evaluate(["2026-01-03", "2026-01-01", "2026-01-03"],
                     RetentionPolicy(daily=10, weekly=0, monthly=0, yearly=0))
        self.assertEqual(r.keep, [date(2026, 1, 1), date(2026, 1, 3)])

    def test_weekly_keeps_newest_per_iso_week(self):
        # 2026-01-05 is a Monday; two full weeks of daily backups.
        days = daily_range(date(2026, 1, 5), 14)
        r = evaluate(days, RetentionPolicy(daily=0, weekly=2, monthly=0, yearly=0))
        self.assertEqual(r.keep, [date(2026, 1, 11), date(2026, 1, 18)])

    def test_monthly_keeps_month_ends_present(self):
        days = daily_range(date(2026, 1, 1), 90)  # Jan 1 .. Mar 31
        r = evaluate(days, RetentionPolicy(daily=0, weekly=0, monthly=2, yearly=0))
        self.assertEqual(r.keep, [date(2026, 2, 28), date(2026, 3, 31)])

    def test_yearly_keeps_last_of_each_year(self):
        days = [date(2024, 6, 1), date(2024, 12, 31), date(2025, 5, 1),
                date(2026, 1, 1)]
        r = evaluate(days, RetentionPolicy(daily=0, weekly=0, monthly=0, yearly=2))
        self.assertEqual(r.keep, [date(2025, 5, 1), date(2026, 1, 1)])

    def test_sparse_periods_count_only_nonempty(self):
        # Only 3 months have backups; monthly=6 keeps all three month-ends.
        days = [date(2026, 1, 15), date(2026, 3, 15), date(2026, 9, 15)]
        r = evaluate(days, RetentionPolicy(daily=0, weekly=0, monthly=6, yearly=0))
        self.assertEqual(r.keep, days)

    def test_reasons_labels(self):
        days = daily_range(date(2026, 12, 1), 31)
        r = evaluate(days, RetentionPolicy(daily=1, weekly=0, monthly=1, yearly=1))
        self.assertEqual(set(r.reasons[date(2026, 12, 31)]),
                         {"daily", "monthly", "yearly"})

    def test_keep_last(self):
        days = daily_range(date(2026, 1, 1), 5)
        r = evaluate(days, RetentionPolicy(daily=0, weekly=0, monthly=0,
                                           yearly=0, keep_last=2))
        self.assertEqual(r.keep, days[-2:])
        self.assertEqual(r.reasons[days[-1]], ("keep_last",))

    def test_zero_policy_deletes_all(self):
        r = evaluate(daily_range(date(2026, 1, 1), 4),
                     RetentionPolicy(0, 0, 0, 0))
        self.assertEqual(len(r.delete), 4)
        self.assertEqual(r.keep, [])

    def test_policy_string_accepted(self):
        days = daily_range(date(2026, 1, 1), 10)
        self.assertEqual(evaluate(days, "3d").keep, days[-3:])

    def test_gfs_union_bounded_by_slots(self):
        days = daily_range(date(2023, 1, 1), 365 * 3)
        policy = RetentionPolicy()
        r = evaluate(days, policy)
        self.assertLessEqual(len(r.keep), policy.total_slots)
        self.assertEqual(len(r.keep) + len(r.delete), len(days))
        self.assertEqual(r.keep[-1], days[-1])  # newest always kept


class TestStats(unittest.TestCase):
    def test_stats_from_result(self):
        days = daily_range(date(2026, 1, 1), 10)
        r = evaluate(days, RetentionPolicy(daily=3, weekly=0, monthly=0, yearly=0))
        s = stats(r)
        self.assertEqual((s["total"], s["kept"], s["deleted"]), (10, 3, 7))
        self.assertEqual(s["span_days"], 2)
        self.assertEqual(s["max_gap_days"], 1)
        self.assertEqual(s["tier_counts"], {"daily": 3})
        self.assertEqual(s["keep_ratio"], 0.3)

    def test_stats_empty(self):
        s = stats([])
        self.assertEqual(s["kept"], 0)
        self.assertIsNone(s["oldest_kept"])
        self.assertEqual(s["span_days"], 0)

    def test_stats_from_lists(self):
        s = stats([date(2026, 1, 1), date(2026, 1, 11)], [date(2026, 1, 5)])
        self.assertEqual(s["span_days"], 10)
        self.assertEqual(s["avg_gap_days"], 10.0)

    def test_to_dict_json_serializable(self):
        r = evaluate(daily_range(date(2026, 1, 1), 30), RetentionPolicy())
        payload = json.loads(json.dumps(r.to_dict()))
        self.assertIn("keep", payload)
        self.assertEqual(payload["stats"]["kept"], len(payload["keep"]))


class TestSimulate(unittest.TestCase):
    def test_simulate_year(self):
        out = simulate("2026-01-01", 365, RetentionPolicy())
        self.assertEqual(out["taken"], 365)
        self.assertLessEqual(out["final_kept"], RetentionPolicy().total_slots)
        self.assertEqual(out["keep"][-1], "2026-12-31")
        self.assertTrue(out["matches_one_shot"])
        self.assertGreaterEqual(out["peak_stored"], out["final_kept"])

    def test_simulate_interval_and_skip_weekends(self):
        out = simulate(date(2026, 1, 5), 14, "7d", skip_weekdays=(5, 6))
        self.assertEqual(out["taken"], 10)  # two Mon-Fri weeks
        out2 = simulate(date(2026, 1, 1), 10, "7d", interval_days=2)
        self.assertEqual(out2["taken"], 5)

    def test_simulate_invalid(self):
        with self.assertRaises(ValueError):
            simulate("2026-01-01", -1)
        with self.assertRaises(ValueError):
            simulate("2026-01-01", 10, interval_days=0)

    def test_timeline_length(self):
        out = simulate("2026-01-01", 30, RetentionPolicy())
        self.assertEqual(len(out["timeline"]), 30)
        self.assertEqual(out["timeline"][-1][1], out["final_kept"])


class TestReportAndCli(unittest.TestCase):
    def test_format_report(self):
        r = evaluate(daily_range(date(2026, 1, 1), 5),
                     RetentionPolicy(daily=2, weekly=0, monthly=0, yearly=0))
        text = format_report(r)
        self.assertIn("KEEP:", text)
        self.assertIn("2026-01-05", text)
        self.assertIn("daily", text)

    def test_cli_evaluate(self):
        self.assertEqual(main(["evaluate", "--daily", "2", "--weekly", "0",
                               "--monthly", "0", "--yearly", "0",
                               "2026-01-01", "2026-01-02", "2026-01-03"]), 0)

    def test_cli_evaluate_file_and_json(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
            fh.write("2026-01-01\n# comment\n2026-01-02\n")
            path = fh.name
        try:
            self.assertEqual(main(["evaluate", "--file", path, "--json"]), 0)
        finally:
            os.unlink(path)

    def test_cli_simulate(self):
        self.assertEqual(main(["simulate", "--start", "2026-01-01",
                               "--days", "60", "--policy", "7d,4w"]), 0)

    def test_cli_bad_date_returns_2(self):
        self.assertEqual(main(["evaluate", "not-a-date"]), 2)


if __name__ == "__main__":
    unittest.main()
