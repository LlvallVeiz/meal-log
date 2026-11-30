"""Nutrition math: Atwater calories, daily summaries and weekly rollups.

All calorie figures use the Atwater general factors, the standard system
used on food labels worldwide:

    protein 4 kcal/g, carbohydrates 4 kcal/g, fat 9 kcal/g

The built-in food database stores calories computed from exactly these
factors, so a portion's calories always agree with its macros.
"""

from __future__ import annotations

from datetime import date, timedelta

__all__ = [
    "DEFAULT_TARGETS",
    "MEAL_TYPES",
    "atwater_kcal",
    "macro_split",
    "daily_summary",
    "weekly_summary",
]

# General reference daily targets for a 2,000 kcal diet (see README.md):
#   protein 50 g and carbs 275 g follow the FDA Daily Values;
#   fat 67 g is ~30 % of energy from fat, a common reference range.
# These are defaults only — users can change them with `meal-log targets`.
DEFAULT_TARGETS = {
    "calories_kcal": 2000.0,
    "protein_g": 50.0,
    "carbs_g": 275.0,
    "fat_g": 67.0,
}

MEAL_TYPES = ("breakfast", "lunch", "dinner", "snack")

# Atwater general factors (kcal per gram).
PROTEIN_KCAL_PER_G = 4.0
CARBS_KCAL_PER_G = 4.0
FAT_KCAL_PER_G = 9.0


def atwater_kcal(protein_g: float, carbs_g: float, fat_g: float) -> float:
    """Calories from macros using the Atwater factors (4/4/9 kcal/g)."""
    return (
        PROTEIN_KCAL_PER_G * protein_g
        + CARBS_KCAL_PER_G * carbs_g
        + FAT_KCAL_PER_G * fat_g
    )


def _round1(value: float) -> float:
    return round(value, 1)


def totals_for(entries: list[dict]) -> dict:
    """Sum calories and macros over a list of log entries."""
    totals = {
        "calories_kcal": 0.0,
        "protein_g": 0.0,
        "carbs_g": 0.0,
        "fat_g": 0.0,
    }
    for entry in entries:
        for key in totals:
            totals[key] += entry[key]
    return {key: _round1(value) for key, value in totals.items()}


def macro_split(totals: dict) -> dict:
    """Share of calories coming from each macro, as percentages.

    The percentages are computed from the macros themselves (Atwater), so
    they always sum to ~100 % (exactly 100 % when total calories > 0,
    up to rounding; 0 % each when nothing was logged).
    """
    protein_kcal = atwater_kcal(totals["protein_g"], 0, 0)
    carbs_kcal = atwater_kcal(0, totals["carbs_g"], 0)
    fat_kcal = atwater_kcal(0, 0, totals["fat_g"])
    total_kcal = protein_kcal + carbs_kcal + fat_kcal
    if total_kcal <= 0:
        return {"protein_pct": 0.0, "carbs_pct": 0.0, "fat_pct": 0.0}
    return {
        "protein_pct": _round1(100 * protein_kcal / total_kcal),
        "carbs_pct": _round1(100 * carbs_kcal / total_kcal),
        "fat_pct": _round1(100 * fat_kcal / total_kcal),
    }


def _compare(actual: float, target: float) -> dict:
    """Actual vs target: remaining (>0 = under target) and status."""
    remaining = _round1(target - actual)
    if remaining > 0:
        status = "under"
    elif remaining < 0:
        status = "over"
    else:
        status = "met"
    return {"actual": _round1(actual), "target": _round1(target),
            "remaining": remaining, "status": status}


def daily_summary(entries: list[dict], targets: dict | None = None) -> dict:
    """Summarise one day of log entries.

    Returns totals, the macro split (kcal share per macro), a per-nutrient
    comparison against ``targets`` (defaults to :data:`DEFAULT_TARGETS`),
    and the entry count.
    """
    targets = dict(DEFAULT_TARGETS) if targets is None else dict(targets)
    totals = totals_for(entries)
    return {
        "entries": len(entries),
        "totals": totals,
        "macro_split": macro_split(totals),
        "vs_targets": {
            "calories_kcal": _compare(totals["calories_kcal"], targets["calories_kcal"]),
            "protein_g": _compare(totals["protein_g"], targets["protein_g"]),
            "carbs_g": _compare(totals["carbs_g"], targets["carbs_g"]),
            "fat_g": _compare(totals["fat_g"], targets["fat_g"]),
        },
    }


def weekly_summary(entries: list[dict], end: date | None = None,
                   days: int = 7) -> dict:
    """Summarise the ``days`` days ending on ``end`` (default: today).

    Returns per-day totals (including days with no entries, shown as zero),
    averages over the whole window, and the best/worst day by calories
    among days that have at least one entry.  ``logged_days`` counts the
    days with entries.
    """
    if days < 1:
        raise ValueError(f"days must be >= 1, got {days}")
    end = date.today() if end is None else end
    start = end - timedelta(days=days - 1)

    by_day: dict[date, list[dict]] = {}
    for entry in entries:
        entry_date = date.fromisoformat(entry["date"])
        if start <= entry_date <= end:
            by_day.setdefault(entry_date, []).append(entry)

    per_day = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        day_entries = by_day.get(day, [])
        per_day.append({
            "date": day.isoformat(),
            "entries": len(day_entries),
            **totals_for(day_entries),
        })

    averages = {
        key: _round1(sum(d[key] for d in per_day) / days)
        for key in ("calories_kcal", "protein_g", "carbs_g", "fat_g")
    }
    logged = [d for d in per_day if d["entries"] > 0]
    best = max(logged, key=lambda d: d["calories_kcal"]) if logged else None
    worst = min(logged, key=lambda d: d["calories_kcal"]) if logged else None

    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "days": days,
        "logged_days": len(logged),
        "per_day": per_day,
        "averages": averages,
        "best_day": best,
        "worst_day": worst,
    }
