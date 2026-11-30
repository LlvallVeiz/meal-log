"""Built-in food database.

The database ships as a JSON file (``data/foods.json``) with ~50 common
foods.  Every entry stores per-100 g values for calories (kcal), protein (g),
carbs (g) and fat (g).  The calorie value of every entry is consistent with
the Atwater factors (protein 4, carbs 4, fat 9 kcal/g) to within rounding —
see :func:`nutrition.atwater_kcal` and the README for details.

Values are approximate reference values modelled on USDA FoodData Central.
They are a starting point for personal logging, not medical advice.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

__all__ = ["Food", "FoodDatabase", "UnknownFoodError"]

_DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "foods.json")


class UnknownFoodError(ValueError):
    """Raised when a food name cannot be found in the database."""


@dataclass(frozen=True)
class Food:
    """One food, with its nutrition values per 100 g."""

    name: str
    category: str
    calories_kcal: float  # per 100 g
    protein_g: float      # per 100 g
    carbs_g: float        # per 100 g
    fat_g: float          # per 100 g

    def portion(self, grams: float) -> dict:
        """Scale the per-100 g values to a portion of ``grams`` grams.

        Returns a dict with keys ``calories_kcal``, ``protein_g``,
        ``carbs_g`` and ``fat_g``, rounded to 1 decimal place.
        """
        if grams <= 0:
            raise ValueError(f"grams must be positive, got {grams}")
        factor = grams / 100.0
        return {
            "calories_kcal": round(self.calories_kcal * factor, 1),
            "protein_g": round(self.protein_g * factor, 1),
            "carbs_g": round(self.carbs_g * factor, 1),
            "fat_g": round(self.fat_g * factor, 1),
        }


class FoodDatabase:
    """The built-in food database, loaded from the bundled JSON file."""

    def __init__(self, path: str = _DATA_PATH) -> None:
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
        self.source_note = payload.get("source", "")
        self._foods: list[Food] = [
            Food(
                name=item["name"],
                category=item["category"],
                calories_kcal=item["per_100g"]["calories_kcal"],
                protein_g=item["per_100g"]["protein_g"],
                carbs_g=item["per_100g"]["carbs_g"],
                fat_g=item["per_100g"]["fat_g"],
            )
            for item in payload["foods"]
        ]
        # Case-insensitive lookup index (exact name match).
        self._by_name = {food.name.lower(): food for food in self._foods}

    def __len__(self) -> int:
        return len(self._foods)

    def all(self) -> list[Food]:
        """All foods, sorted by category then name."""
        return sorted(self._foods, key=lambda f: (f.category, f.name))

    def categories(self) -> list[str]:
        """Category names present in the database, sorted."""
        return sorted({food.category for food in self._foods})

    def by_category(self, category: str) -> list[Food]:
        """Foods in ``category`` (case-insensitive), sorted by name."""
        return sorted(
            (f for f in self._foods if f.category.lower() == category.lower()),
            key=lambda f: f.name,
        )

    def search(self, query: str) -> list[Food]:
        """Case-insensitive substring search over food names."""
        needle = query.strip().lower()
        if not needle:
            return self.all()
        return [f for f in self.all() if needle in f.name.lower()]

    def get(self, name: str) -> Food:
        """Look up a food by (case-insensitive) exact name.

        Raises :class:`UnknownFoodError` with a list of close matches when
        the name is not found.
        """
        key = name.strip().lower()
        food = self._by_name.get(key)
        if food is not None:
            return food
        matches = self.search(name)
        hint = ""
        if matches:
            hint = " Did you mean: " + ", ".join(f.name for f in matches[:5]) + "?"
        raise UnknownFoodError(f"Unknown food: {name!r}.{hint}")
