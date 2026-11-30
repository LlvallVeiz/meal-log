"""JSON storage for the meal log and user settings.

Layout inside the data directory (default ``~/.meal-log/``):

    log.json       list of meal entries (one JSON object per entry)
    settings.json  user settings, currently just the daily targets

An entry looks like::

    {
      "id": "a1b2c3d4",
      "date": "2026-11-30",
      "meal": "lunch",
      "food": "Cooked white rice",
      "grams": 200.0,
      "calories_kcal": 252.0,
      "protein_g": 5.4,
      "carbs_g": 56.0,
      "fat_g": 0.6
    }

Custom foods are stored with ``"food": "Custom: <name>"`` and
``"custom": true``.
"""

from __future__ import annotations

import json
import os
import uuid

from .nutrition import DEFAULT_TARGETS, MEAL_TYPES

__all__ = ["LogStore", "ValidationError"]


class ValidationError(ValueError):
    """Raised when user input fails validation (bad date, grams, ...)."""


def parse_date(value: str) -> str:
    """Validate an ISO date (``YYYY-MM-DD``) and return it normalised.

    Raises :class:`ValidationError` on bad format or impossible dates.
    """
    from datetime import date as _date

    try:
        parsed = _date.fromisoformat(value)
    except ValueError:
        raise ValidationError(
            f"Bad date {value!r}: expected YYYY-MM-DD, e.g. 2026-11-30"
        ) from None
    return parsed.isoformat()


def validate_meal(meal: str) -> str:
    """Validate a meal type; returns it lower-cased."""
    meal = meal.strip().lower()
    if meal not in MEAL_TYPES:
        raise ValidationError(
            f"Bad meal type {meal!r}: expected one of {', '.join(MEAL_TYPES)}"
        )
    return meal


def validate_grams(grams: float) -> float:
    """Grams must be a positive number."""
    if grams <= 0:
        raise ValidationError(f"Grams must be positive, got {grams}")
    return grams


def validate_macros(protein_g: float, carbs_g: float, fat_g: float) -> None:
    """Custom-food macros must not be negative."""
    for label, value in (("protein", protein_g), ("carbs", carbs_g),
                         ("fat", fat_g)):
        if value < 0:
            raise ValidationError(f"{label} must not be negative, got {value}")


class LogStore:
    """Meal log + settings stored as JSON files in a data directory."""

    def __init__(self, data_dir: str) -> None:
        self.data_dir = os.path.expanduser(data_dir)
        self.log_path = os.path.join(self.data_dir, "log.json")
        self.settings_path = os.path.join(self.data_dir, "settings.json")
        os.makedirs(self.data_dir, exist_ok=True)

    # -- log ---------------------------------------------------------------

    def load_entries(self) -> list[dict]:
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path, encoding="utf-8") as fh:
            return json.load(fh)

    def _save_entries(self, entries: list[dict]) -> None:
        with open(self.log_path, "w", encoding="utf-8") as fh:
            json.dump(entries, fh, indent=2, ensure_ascii=False)
            fh.write("\n")

    def add_entry(self, *, date: str, meal: str, food: str, grams: float,
                  calories_kcal: float, protein_g: float, carbs_g: float,
                  fat_g: float, custom: bool = False) -> dict:
        """Validate and append one entry; returns the stored entry."""
        date = parse_date(date)
        meal = validate_meal(meal)
        grams = validate_grams(grams)
        validate_macros(protein_g, carbs_g, fat_g)
        entry = {
            "id": uuid.uuid4().hex[:8],
            "date": date,
            "meal": meal,
            "food": food,
            "grams": grams,
            "calories_kcal": round(calories_kcal, 1),
            "protein_g": round(protein_g, 1),
            "carbs_g": round(carbs_g, 1),
            "fat_g": round(fat_g, 1),
            "custom": custom,
        }
        entries = self.load_entries()
        entries.append(entry)
        self._save_entries(entries)
        return entry

    def list_entries(self, date: str | None = None,
                     meal: str | None = None) -> list[dict]:
        """All entries, optionally filtered by date and/or meal type."""
        entries = self.load_entries()
        if date is not None:
            date = parse_date(date)
            entries = [e for e in entries if e["date"] == date]
        if meal is not None:
            meal = validate_meal(meal)
            entries = [e for e in entries if e["meal"] == meal]
        return entries

    # -- settings / targets -------------------------------------------------

    def load_targets(self) -> dict:
        """Daily targets, falling back to the defaults when unset."""
        targets = dict(DEFAULT_TARGETS)
        if os.path.exists(self.settings_path):
            with open(self.settings_path, encoding="utf-8") as fh:
                stored = json.load(fh).get("targets", {})
            for key in DEFAULT_TARGETS:
                if key in stored:
                    targets[key] = float(stored[key])
        return targets

    def save_targets(self, **targets: float) -> dict:
        """Set (and persist) one or more daily targets; returns the result.

        Every supplied value must be positive.  Unsupplied targets keep
        their current value.
        """
        current = self.load_targets()
        for key, value in targets.items():
            if key not in DEFAULT_TARGETS:
                raise ValidationError(f"Unknown target {key!r}")
            if value <= 0:
                raise ValidationError(f"Target {key} must be positive, got {value}")
            current[key] = float(value)
        with open(self.settings_path, "w", encoding="utf-8") as fh:
            json.dump({"targets": current}, fh, indent=2)
            fh.write("\n")
        return current
