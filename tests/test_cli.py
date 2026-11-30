"""CLI tests, including a subprocess smoke test of the real commands."""

import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

sys.path.insert(0, ROOT)

from meal_log.cli import main  # noqa: E402
from meal_log.store import LogStore  # noqa: E402


class TestCliFunctions(unittest.TestCase):
    """Call the CLI entry point in-process with a temp data dir."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *argv):
        return main(["--data-dir", self.data_dir, *argv])

    def test_add_summary_round_trip(self):
        self.assertEqual(
            self.cli("add", "--food", "Banana", "--grams", "120",
                     "--meal", "breakfast", "--date", "2026-11-30"), 0)
        self.assertEqual(
            self.cli("add", "--food", "Cooked white rice", "--grams", "200",
                     "--meal", "lunch", "--date", "2026-11-30"), 0)
        self.assertEqual(self.cli("summary", "--date", "2026-11-30"), 0)
        entries = LogStore(self.data_dir).list_entries(date="2026-11-30")
        self.assertEqual(len(entries), 2)
        # 120 g banana (117.6 kcal) + 200 g rice (252 kcal) = 369.6 kcal.
        total = sum(e["calories_kcal"] for e in entries)
        self.assertAlmostEqual(total, 369.6, places=1)

    def test_add_custom_food(self):
        code = self.cli("add", "--custom", "Homemade soup", "--grams", "250",
                        "--meal", "dinner", "--date", "2026-11-30",
                        "--protein", "4", "--carbs", "8", "--fat", "3")
        self.assertEqual(code, 0)
        entry = LogStore(self.data_dir).list_entries()[0]
        self.assertEqual(entry["food"], "Custom: Homemade soup")
        self.assertTrue(entry["custom"])
        # Atwater: (4*4 + 4*8 + 9*3) * 2.5 = 75 * 2.5 = 187.5 kcal.
        self.assertEqual(entry["calories_kcal"], 187.5)

    def test_add_unknown_food_fails(self):
        self.assertEqual(
            self.cli("add", "--food", "Unicorn steak", "--grams", "100"), 2)
        self.assertEqual(LogStore(self.data_dir).list_entries(), [])

    def test_add_zero_grams_fails(self):
        self.assertEqual(
            self.cli("add", "--food", "Banana", "--grams", "0"), 2)
        self.assertEqual(
            self.cli("add", "--food", "Banana", "--grams", "-50"), 2)

    def test_add_bad_date_fails(self):
        self.assertEqual(
            self.cli("add", "--food", "Banana", "--grams", "100",
                     "--date", "30-11-2026"), 2)

    def test_add_custom_negative_macro_fails(self):
        self.assertEqual(
            self.cli("add", "--custom", "Bad soup", "--grams", "100",
                     "--protein", "-1", "--carbs", "5", "--fat", "2"), 2)

    def test_add_custom_missing_macro_fails(self):
        self.assertEqual(
            self.cli("add", "--custom", "Bad soup", "--grams", "100",
                     "--protein", "4", "--carbs", "5"), 2)

    def test_targets_view_and_set(self):
        self.assertEqual(self.cli("targets"), 0)
        self.assertEqual(self.cli("targets", "--kcal", "2200",
                                  "--protein", "90"), 0)
        targets = LogStore(self.data_dir).load_targets()
        self.assertEqual(targets["calories_kcal"], 2200.0)
        self.assertEqual(targets["protein_g"], 90.0)

    def test_foods_search(self):
        self.assertEqual(self.cli("foods", "--search", "rice"), 0)
        self.assertEqual(self.cli("foods", "--category", "fish"), 0)
        self.assertEqual(self.cli("foods"), 0)

    def test_weekly_and_list(self):
        self.cli("add", "--food", "Banana", "--grams", "100",
                 "--date", "2026-11-30")
        self.assertEqual(self.cli("weekly", "--end-date", "2026-11-30"), 0)
        self.assertEqual(self.cli("list", "--date", "2026-11-30"), 0)

    def test_export_csv_and_json(self):
        self.cli("add", "--food", "Banana", "--grams", "100",
                 "--date", "2026-11-30")
        csv_path = os.path.join(self.data_dir, "out.csv")
        self.assertEqual(self.cli("export", "--format", "csv",
                                  "--out", csv_path), 0)
        with open(csv_path, newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["food"], "Banana")
        self.assertEqual(rows[0]["calories_kcal"], "98.0")

        json_path = os.path.join(self.data_dir, "out.json")
        self.assertEqual(self.cli("export", "--format", "json",
                                  "--out", json_path), 0)
        with open(json_path) as fh:
            data = json.load(fh)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["food"], "Banana")


class TestCliSubprocessSmoke(unittest.TestCase):
    """Run the real `python -m meal_log` commands in a temp data dir."""

    def _run_cli(self, data_dir, *argv):
        return subprocess.run(
            [sys.executable, "-m", "meal_log", "--data-dir", data_dir, *argv],
            cwd=ROOT, capture_output=True, text=True, timeout=30)

    def test_smoke_add_summary_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            add = self._run_cli(tmp, "add", "--food", "Cooked white rice",
                                "--grams", "200", "--meal", "lunch",
                                "--date", "2026-11-30")
            self.assertEqual(add.returncode, 0, add.stderr)
            self.assertIn("Added", add.stdout)

            summary = self._run_cli(tmp, "summary", "--date", "2026-11-30")
            self.assertEqual(summary.returncode, 0, summary.stderr)
            self.assertIn("252 kcal", summary.stdout)

            out_csv = os.path.join(tmp, "export.csv")
            export = self._run_cli(tmp, "export", "--format", "csv",
                                   "--out", out_csv)
            self.assertEqual(export.returncode, 0, export.stderr)
            with open(out_csv, newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["food"], "Cooked white rice")

            # The log file on disk really exists and is valid JSON.
            with open(os.path.join(tmp, "log.json")) as fh:
                self.assertEqual(len(json.load(fh)), 1)

    def test_smoke_bad_input_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = self._run_cli(tmp, "add", "--food", "No such food",
                                "--grams", "100")
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("error", bad.stderr)


if __name__ == "__main__":
    unittest.main()
