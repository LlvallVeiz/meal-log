"""Tests for food database, storage, validation and CSV export."""

import csv
import io
import json
import os
import tempfile
import unittest

from meal_log.foods import FoodDatabase, UnknownFoodError
from meal_log.nutrition import atwater_kcal
from meal_log.store import LogStore, ValidationError, parse_date, validate_grams


class TestFoodDatabase(unittest.TestCase):
    def setUp(self):
        self.db = FoodDatabase()

    def test_has_about_40_foods(self):
        self.assertGreaterEqual(len(self.db), 40)

    def test_every_food_is_atwater_consistent(self):
        # Stored kcal must agree with 4/4/9 from the stored macros
        # (within 0.5 kcal of rounding).
        for food in self.db.all():
            expected = atwater_kcal(food.protein_g, food.carbs_g, food.fat_g)
            self.assertAlmostEqual(food.calories_kcal, expected, delta=0.5,
                                   msg=food.name)

    def test_portion_doubles_at_200g(self):
        rice = self.db.get("Cooked white rice")
        per_100 = rice.portion(100)
        per_200 = rice.portion(200)
        for key in per_100:
            self.assertAlmostEqual(per_200[key], 2 * per_100[key], places=0)

    def test_portion_known_case(self):
        # Cooked white rice: 126 kcal / 2.7 P / 28.0 C / 0.3 F per 100 g,
        # so 200 g -> 252 kcal, 5.4 P, 56.0 C, 0.6 F.
        rice = self.db.get("Cooked white rice")
        self.assertEqual(rice.portion(200), {
            "calories_kcal": 252.0, "protein_g": 5.4,
            "carbs_g": 56.0, "fat_g": 0.6})

    def test_lookup_is_case_insensitive(self):
        self.assertEqual(self.db.get("banana").name, "Banana")
        self.assertEqual(self.db.get("BANANA").name, "Banana")

    def test_unknown_food_raises_with_hint(self):
        with self.assertRaises(UnknownFoodError) as ctx:
            self.db.get("dragon fruit smoothie")
        self.assertIn("Unknown food", str(ctx.exception))

    def test_search(self):
        names = [f.name for f in self.db.search("rice")]
        self.assertIn("Cooked white rice", names)
        self.assertIn("Cooked brown rice", names)
        self.assertEqual(self.db.search("zzz-no-such-food"), [])

    def test_categories(self):
        self.assertIn("grains", self.db.categories())
        self.assertIn("fruit", self.db.categories())
        self.assertGreater(len(self.db.by_category("fish")), 0)


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = LogStore(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _add(self, **overrides):
        entry = {"date": "2026-11-30", "meal": "lunch", "food": "Banana",
                 "grams": 100.0, "calories_kcal": 98.0, "protein_g": 1.1,
                 "carbs_g": 22.8, "fat_g": 0.3}
        entry.update(overrides)
        return self.store.add_entry(**entry)

    def test_add_list_round_trip_persists_to_disk(self):
        self._add()
        self._add(food="Apple", calories_kcal=58.0, protein_g=0.3,
                  carbs_g=13.8, fat_g=0.2)
        # A fresh store on the same directory sees both entries.
        fresh = LogStore(self.tmp.name)
        entries = fresh.list_entries()
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["food"], "Banana")
        self.assertEqual(entries[1]["food"], "Apple")
        # The JSON file on disk really holds them.
        with open(os.path.join(self.tmp.name, "log.json")) as fh:
            self.assertEqual(len(json.load(fh)), 2)

    def test_list_filtered_by_date(self):
        self._add(date="2026-11-29")
        self._add(date="2026-11-30")
        self._add(date="2026-11-30", food="Apple")
        only_30 = self.store.list_entries(date="2026-11-30")
        self.assertEqual(len(only_30), 2)
        self.assertTrue(all(e["date"] == "2026-11-30" for e in only_30))
        only_29 = self.store.list_entries(date="2026-11-29")
        self.assertEqual(len(only_29), 1)

    def test_list_filtered_by_meal(self):
        self._add(meal="breakfast")
        self._add(meal="dinner")
        self.assertEqual(len(self.store.list_entries(meal="breakfast")), 1)
        self.assertEqual(len(self.store.list_entries(meal="dinner")), 1)

    def test_targets_default_and_persist(self):
        defaults = self.store.load_targets()
        self.assertEqual(defaults["calories_kcal"], 2000.0)
        self.assertEqual(defaults["protein_g"], 50.0)
        updated = self.store.save_targets(calories_kcal=2200, protein_g=90)
        self.assertEqual(updated["calories_kcal"], 2200.0)
        self.assertEqual(updated["protein_g"], 90.0)
        self.assertEqual(updated["carbs_g"], 275.0)  # untouched stays default
        fresh = LogStore(self.tmp.name)
        self.assertEqual(fresh.load_targets()["calories_kcal"], 2200.0)

    def test_targets_reject_non_positive(self):
        with self.assertRaises(ValidationError):
            self.store.save_targets(calories_kcal=0)
        with self.assertRaises(ValidationError):
            self.store.save_targets(fat_g=-5)

    def test_targets_reject_unknown_key(self):
        with self.assertRaises(ValidationError):
            self.store.save_targets(vitamin_c=10)


class TestValidation(unittest.TestCase):
    def test_bad_date_formats_rejected(self):
        for bad in ("30-11-2026", "2026/11/30", "2026-13-01", "2026-02-30",
                    "not-a-date", "2026-1-5"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValidationError):
                    parse_date(bad)

    def test_good_date_accepted(self):
        self.assertEqual(parse_date("2026-11-30"), "2026-11-30")

    def test_zero_and_negative_grams_rejected(self):
        for bad in (0, -1, -100.5):
            with self.subTest(bad=bad):
                with self.assertRaises(ValidationError):
                    validate_grams(bad)

    def test_add_rejects_bad_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = LogStore(tmp)
            base = dict(date="2026-11-30", meal="lunch", food="Banana",
                        calories_kcal=98.0, protein_g=1.1, carbs_g=22.8,
                        fat_g=0.3)
            with self.assertRaises(ValidationError):
                store.add_entry(grams=0, **base)
            with self.assertRaises(ValidationError):
                store.add_entry(grams=-50, **base)
            with self.assertRaises(ValidationError):
                store.add_entry(grams=100, **{**base, "date": "30/11/2026"})
            with self.assertRaises(ValidationError):
                store.add_entry(grams=100, **{**base, "meal": "brunch"})
            with self.assertRaises(ValidationError):
                store.add_entry(grams=100, **{**base, "protein_g": -1})
            self.assertEqual(store.list_entries(), [])


class TestCsvExport(unittest.TestCase):
    def test_csv_shape_and_values_match_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = LogStore(tmp)
            store.add_entry(date="2026-11-30", meal="breakfast", food="Banana",
                            grams=120.0, calories_kcal=117.6, protein_g=1.3,
                            carbs_g=27.4, fat_g=0.4)
            store.add_entry(date="2026-11-30", meal="lunch", food="Apple",
                            grams=100.0, calories_kcal=58.0, protein_g=0.3,
                            carbs_g=13.8, fat_g=0.2)
            entries = store.list_entries()
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=[
                "id", "date", "meal", "food", "grams", "calories_kcal",
                "protein_g", "carbs_g", "fat_g"])
            writer.writeheader()
            for entry in entries:
                writer.writerow({c: entry[c] for c in writer.fieldnames})
            buf.seek(0)
            rows = list(csv.DictReader(buf))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["food"], "Banana")
            self.assertEqual(rows[0]["grams"], "120.0")
            self.assertEqual(rows[0]["calories_kcal"], "117.6")
            self.assertEqual(rows[1]["food"], "Apple")
            self.assertEqual(rows[1]["date"], "2026-11-30")
            self.assertEqual(rows[1]["meal"], "lunch")


if __name__ == "__main__":
    unittest.main()
