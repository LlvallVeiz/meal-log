"""Tests for the nutrition math in meal_log.nutrition."""

import unittest
from datetime import date

from meal_log.nutrition import (
    DEFAULT_TARGETS,
    atwater_kcal,
    daily_summary,
    macro_split,
    weekly_summary,
)


def _entry(day, kcal, protein, carbs, fat, meal="lunch", food="Test food"):
    return {"id": "x", "date": day, "meal": meal, "food": food,
            "grams": 100.0, "calories_kcal": kcal, "protein_g": protein,
            "carbs_g": carbs, "fat_g": fat, "custom": False}


class TestAtwater(unittest.TestCase):
    def test_pure_protein(self):
        # 100 g of pure protein = 4 * 100 = 400 kcal.
        self.assertEqual(atwater_kcal(100, 0, 0), 400)

    def test_pure_carbs(self):
        self.assertEqual(atwater_kcal(0, 100, 0), 400)

    def test_pure_fat(self):
        self.assertEqual(atwater_kcal(0, 0, 100), 900)

    def test_mixed_known_case(self):
        # A food with 10 g protein, 20 g carbs, 5 g fat per 100 g:
        # 4*10 + 4*20 + 9*5 = 40 + 80 + 45 = 165 kcal.
        self.assertEqual(atwater_kcal(10, 20, 5), 165)

    def test_zero(self):
        self.assertEqual(atwater_kcal(0, 0, 0), 0)


class TestMacroSplit(unittest.TestCase):
    def test_split_matches_hand_computed(self):
        # 25 g protein (100 kcal), 25 g carbs (100 kcal), 0 g fat:
        # 50 % protein, 50 % carbs, 0 % fat.
        totals = {"calories_kcal": 200, "protein_g": 25, "carbs_g": 25, "fat_g": 0}
        self.assertEqual(macro_split(totals),
                         {"protein_pct": 50.0, "carbs_pct": 50.0, "fat_pct": 0.0})

    def test_split_sums_to_100(self):
        totals = {"calories_kcal": 500, "protein_g": 30, "carbs_g": 50, "fat_g": 20}
        split = macro_split(totals)
        self.assertAlmostEqual(
            split["protein_pct"] + split["carbs_pct"] + split["fat_pct"],
            100.0, places=0)
        # Hand-computed: P 120/500=24 %, C 200/500=40 %, F 180/500=36 %.
        self.assertEqual(split["protein_pct"], 24.0)
        self.assertEqual(split["carbs_pct"], 40.0)
        self.assertEqual(split["fat_pct"], 36.0)

    def test_empty_day_is_zero(self):
        totals = {"calories_kcal": 0, "protein_g": 0, "carbs_g": 0, "fat_g": 0}
        self.assertEqual(macro_split(totals),
                         {"protein_pct": 0.0, "carbs_pct": 0.0, "fat_pct": 0.0})


class TestDailySummary(unittest.TestCase):
    def test_totals_aggregate_multiple_entries(self):
        entries = [
            _entry("2026-11-30", 252, 5.4, 56.0, 0.6),   # 200 g white rice
            _entry("2026-11-30", 156, 31.0, 0.0, 3.6),   # 100 g chicken breast
            _entry("2026-11-30", 98, 1.1, 22.8, 0.3),    # banana
        ]
        summary = daily_summary(entries)
        self.assertEqual(summary["entries"], 3)
        self.assertEqual(summary["totals"]["calories_kcal"], 506.0)
        self.assertEqual(summary["totals"]["protein_g"], 37.5)
        self.assertEqual(summary["totals"]["carbs_g"], 78.8)
        self.assertEqual(summary["totals"]["fat_g"], 4.5)

    def test_target_comparison_under_and_over(self):
        entries = [_entry("2026-11-30", 2500, 40, 300, 90)]
        summary = daily_summary(entries)
        vs = summary["vs_targets"]
        self.assertEqual(vs["calories_kcal"]["status"], "over")
        self.assertEqual(vs["calories_kcal"]["remaining"], -500.0)
        self.assertEqual(vs["protein_g"]["status"], "under")
        self.assertEqual(vs["protein_g"]["remaining"], 10.0)
        self.assertEqual(vs["carbs_g"]["status"], "over")
        self.assertEqual(vs["carbs_g"]["remaining"], -25.0)
        self.assertEqual(vs["fat_g"]["status"], "over")
        self.assertEqual(vs["fat_g"]["remaining"], -23.0)

    def test_target_met_exactly(self):
        entries = [_entry("2026-11-30", 2000, 50, 275, 67)]
        summary = daily_summary(entries)
        for cmp_ in summary["vs_targets"].values():
            self.assertEqual(cmp_["status"], "met")
            self.assertEqual(cmp_["remaining"], 0.0)

    def test_empty_day(self):
        summary = daily_summary([])
        self.assertEqual(summary["entries"], 0)
        self.assertEqual(summary["totals"]["calories_kcal"], 0.0)
        self.assertEqual(summary["vs_targets"]["calories_kcal"]["status"], "under")

    def test_custom_targets(self):
        entries = [_entry("2026-11-30", 1800, 80, 150, 60)]
        targets = dict(DEFAULT_TARGETS, calories_kcal=1800, protein_g=80)
        summary = daily_summary(entries, targets)
        self.assertEqual(summary["vs_targets"]["calories_kcal"]["status"], "met")
        self.assertEqual(summary["vs_targets"]["protein_g"]["status"], "met")


class TestWeeklySummary(unittest.TestCase):
    def test_averages_over_known_7_day_fixture(self):
        # 7 days: 2026-11-24 .. 2026-11-30. Two entries on day 1,
        # one entry on day 4, nothing on the other days.
        entries = [
            _entry("2026-11-24", 500, 20, 60, 10),
            _entry("2026-11-24", 300, 10, 30, 10),
            _entry("2026-11-27", 1000, 40, 100, 30),
        ]
        result = weekly_summary(entries, end=date(2026, 11, 30), days=7)
        self.assertEqual(result["start"], "2026-11-24")
        self.assertEqual(result["end"], "2026-11-30")
        self.assertEqual(result["days"], 7)
        self.assertEqual(result["logged_days"], 2)
        # Averages divide by all 7 days, including zero days:
        # kcal (800 + 1000) / 7 = 257.1
        self.assertEqual(result["averages"]["calories_kcal"], 257.1)
        self.assertEqual(result["averages"]["protein_g"], 10.0)
        self.assertEqual(result["averages"]["carbs_g"], 27.1)
        self.assertEqual(result["averages"]["fat_g"], 7.1)
        # Per-day totals: day 1 = 800 kcal, day 4 = 1000 kcal, rest 0.
        by_date = {d["date"]: d for d in result["per_day"]}
        self.assertEqual(by_date["2026-11-24"]["calories_kcal"], 800.0)
        self.assertEqual(by_date["2026-11-24"]["entries"], 2)
        self.assertEqual(by_date["2026-11-27"]["calories_kcal"], 1000.0)
        self.assertEqual(by_date["2026-11-25"]["calories_kcal"], 0.0)
        self.assertEqual(by_date["2026-11-25"]["entries"], 0)
        # Best = highest calories among logged days, worst = lowest.
        self.assertEqual(result["best_day"]["date"], "2026-11-27")
        self.assertEqual(result["worst_day"]["date"], "2026-11-24")

    def test_empty_week(self):
        result = weekly_summary([], end=date(2026, 11, 30), days=7)
        self.assertEqual(result["logged_days"], 0)
        self.assertEqual(result["averages"]["calories_kcal"], 0.0)
        self.assertIsNone(result["best_day"])
        self.assertIsNone(result["worst_day"])

    def test_entries_outside_window_ignored(self):
        entries = [_entry("2026-11-01", 9999, 0, 0, 0)]
        result = weekly_summary(entries, end=date(2026, 11, 30), days=7)
        self.assertEqual(result["averages"]["calories_kcal"], 0.0)
        self.assertEqual(result["logged_days"], 0)

    def test_bad_days_rejected(self):
        with self.assertRaises(ValueError):
            weekly_summary([], end=date(2026, 11, 30), days=0)


if __name__ == "__main__":
    unittest.main()
