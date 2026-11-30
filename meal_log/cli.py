"""Command-line interface for meal-log.

Subcommands (run ``meal-log <cmd> --help`` for details):

    add      log a meal entry (database food or custom food)
    list     show logged entries, optionally filtered by date/meal
    summary  daily totals, macro split and comparison vs targets
    targets  view or change the daily targets
    weekly   per-day totals for the last 7 days, averages, best/worst day
    export   dump the log as CSV or JSON
    foods    list / search the built-in food database

Data lives in ``--data-dir`` (default ``~/.meal-log/``), so tests and
real use never share files.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import date

from .foods import FoodDatabase, UnknownFoodError
from .nutrition import (
    DEFAULT_TARGETS,
    MEAL_TYPES,
    atwater_kcal,
    daily_summary,
    weekly_summary,
)
from .store import LogStore, ValidationError

__all__ = ["main", "build_parser"]

DEFAULT_DATA_DIR = "~/.meal-log"
EXPORT_COLUMNS = ["id", "date", "meal", "food", "grams",
                  "calories_kcal", "protein_g", "carbs_g", "fat_g"]


def _today() -> str:
    return date.today().isoformat()


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _error(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 2


def _fmt(value: float) -> str:
    """Format a number without a trailing '.0' when it is whole."""
    return f"{value:g}"


# ---------------------------------------------------------------------------
# subcommand implementations
# ---------------------------------------------------------------------------

def cmd_add(args, store: LogStore, db: FoodDatabase) -> int:
    if args.food is not None and args.custom is not None:
        return _error("use either --food or --custom, not both")
    if args.food is None and args.custom is None:
        return _error("specify a food with --food NAME or a custom food with --custom NAME")

    try:
        if args.food is not None:
            food = db.get(args.food)
            macros = food.portion(args.grams)
            label, custom = food.name, False
        else:
            for macro in ("protein", "carbs", "fat"):
                if getattr(args, macro) is None:
                    return _error(
                        f"custom food needs --{macro} (grams of {macro} per 100 g)")
            label, custom = f"Custom: {args.custom}", True
            factor = args.grams / 100.0
            macros = {
                "calories_kcal": round(atwater_kcal(args.protein, args.carbs, args.fat) * factor, 1),
                "protein_g": round(args.protein * factor, 1),
                "carbs_g": round(args.carbs * factor, 1),
                "fat_g": round(args.fat * factor, 1),
            }
        entry = store.add_entry(
            date=args.date or _today(),
            meal=args.meal,
            food=label,
            grams=args.grams,
            custom=custom,
            **macros,
        )
    except (UnknownFoodError, ValidationError, ValueError) as exc:
        return _error(str(exc))

    print(f"Added [{entry['id']}] {entry['date']} {entry['meal']}: "
          f"{entry['food']} — {_fmt(entry['grams'])} g, "
          f"{_fmt(entry['calories_kcal'])} kcal "
          f"(P {_fmt(entry['protein_g'])} g, "
          f"C {_fmt(entry['carbs_g'])} g, F {_fmt(entry['fat_g'])} g)")
    return 0


def cmd_list(args, store: LogStore, db: FoodDatabase) -> int:
    try:
        entries = store.list_entries(date=args.date, meal=args.meal)
    except ValidationError as exc:
        return _error(str(exc))
    if not entries:
        print("No entries logged" + (f" for {args.date}" if args.date else "") + ".")
        return 0
    print(f"{'DATE':<11}{'MEAL':<10}{'FOOD':<32}{'GRAMS':>7}  "
          f"{'KCAL':>7}  {'P':>6}  {'C':>6}  {'F':>6}")
    for e in entries:
        print(f"{e['date']:<11}{e['meal']:<10}{e['food'][:31]:<32}"
              f"{_fmt(e['grams']):>7}  {_fmt(e['calories_kcal']):>7}  "
              f"{_fmt(e['protein_g']):>6}  {_fmt(e['carbs_g']):>6}  "
              f"{_fmt(e['fat_g']):>6}")
    return 0


def cmd_summary(args, store: LogStore, db: FoodDatabase) -> int:
    day = args.date or _today()
    try:
        entries = store.list_entries(date=day)
    except ValidationError as exc:
        return _error(str(exc))
    summary = daily_summary(entries, store.load_targets())
    totals = summary["totals"]
    split = summary["macro_split"]
    print(f"Summary for {day} ({summary['entries']} entries)")
    print(f"  Calories: {_fmt(totals['calories_kcal'])} kcal")
    print(f"  Protein:  {_fmt(totals['protein_g'])} g")
    print(f"  Carbs:    {_fmt(totals['carbs_g'])} g")
    print(f"  Fat:      {_fmt(totals['fat_g'])} g")
    print(f"  Macro split (by calories): protein {split['protein_pct']}%, "
          f"carbs {split['carbs_pct']}%, fat {split['fat_pct']}%")
    print("  vs daily targets:")
    labels = {"calories_kcal": ("Calories", "kcal"),
              "protein_g": ("Protein", "g"),
              "carbs_g": ("Carbs", "g"),
              "fat_g": ("Fat", "g")}
    for key, (label, unit) in labels.items():
        cmp_ = summary["vs_targets"][key]
        if cmp_["status"] == "under":
            note = f"{_fmt(cmp_['remaining'])} {unit} remaining"
        elif cmp_["status"] == "over":
            note = f"{_fmt(-cmp_['remaining'])} {unit} over target"
        else:
            note = "target met exactly"
        print(f"    {label:<9} {_fmt(cmp_['actual'])} / {_fmt(cmp_['target'])} {unit} — {note}")
    return 0


def cmd_targets(args, store: LogStore, db: FoodDatabase) -> int:
    updates = {key: getattr(args, key) for key in DEFAULT_TARGETS
               if getattr(args, key) is not None}
    try:
        targets = store.save_targets(**updates) if updates else store.load_targets()
    except ValidationError as exc:
        return _error(str(exc))
    print("Daily targets:")
    print(f"  Calories: {targets['calories_kcal']:g} kcal")
    print(f"  Protein:  {targets['protein_g']:g} g")
    print(f"  Carbs:    {targets['carbs_g']:g} g")
    print(f"  Fat:      {targets['fat_g']:g} g")
    if updates:
        print("(updated)")
    return 0


def cmd_weekly(args, store: LogStore, db: FoodDatabase) -> int:
    try:
        end = date.fromisoformat(args.end_date) if args.end_date else date.today()
    except ValueError:
        return _error(f"Bad date {args.end_date!r}: expected YYYY-MM-DD")
    summary = weekly_summary(store.load_entries(), end=end, days=args.days)
    print(f"Weekly summary {summary['start']} → {summary['end']} "
          f"({summary['logged_days']}/{summary['days']} days logged)")
    print(f"{'DATE':<11}{'ENTRIES':>8}  {'KCAL':>7}  {'P':>6}  {'C':>6}  {'F':>6}")
    for d in summary["per_day"]:
        print(f"{d['date']:<11}{d['entries']:>8}  "
              f"{_fmt(d['calories_kcal']):>7}  {_fmt(d['protein_g']):>6}  "
              f"{_fmt(d['carbs_g']):>6}  {_fmt(d['fat_g']):>6}")
    avg = summary["averages"]
    print(f"Daily averages: {_fmt(avg['calories_kcal'])} kcal, "
          f"P {_fmt(avg['protein_g'])} g, C {_fmt(avg['carbs_g'])} g, "
          f"F {_fmt(avg['fat_g'])} g")
    if summary["best_day"] is not None:
        print(f"Highest-calorie day: {summary['best_day']['date']} "
              f"({_fmt(summary['best_day']['calories_kcal'])} kcal)")
        print(f"Lowest-calorie day:  {summary['worst_day']['date']} "
              f"({_fmt(summary['worst_day']['calories_kcal'])} kcal)")
    else:
        print("No entries in this period.")
    return 0


def cmd_export(args, store: LogStore, db: FoodDatabase) -> int:
    entries = store.list_entries()
    out = open(args.out, "w", encoding="utf-8", newline="") if args.out else sys.stdout
    try:
        if args.format == "csv":
            writer = csv.DictWriter(out, fieldnames=EXPORT_COLUMNS)
            writer.writeheader()
            for entry in entries:
                writer.writerow({col: entry[col] for col in EXPORT_COLUMNS})
        else:
            json.dump(entries, out, indent=2, ensure_ascii=False)
            out.write("\n")
    finally:
        if args.out:
            out.close()
    if args.out:
        print(f"Exported {len(entries)} entries to {args.out}")
    return 0


def cmd_foods(args, store: LogStore, db: FoodDatabase) -> int:
    if args.category:
        foods = db.by_category(args.category)
        if not foods:
            print(f"No foods in category {args.category!r}. "
                  f"Categories: {', '.join(db.categories())}")
            return 0
    elif args.search:
        foods = db.search(args.search)
    else:
        foods = db.all()
    if not foods:
        print(f"No foods matching {args.search!r}.")
        return 0
    print(f"{'FOOD':<32}{'CATEGORY':<12}{'KCAL':>6}  {'P':>5}  {'C':>5}  {'F':>5}   (per 100 g)")
    for f in foods:
        print(f"{f.name[:31]:<32}{f.category:<12}"
              f"{_fmt(f.calories_kcal):>6}  {_fmt(f.protein_g):>5}  "
              f"{_fmt(f.carbs_g):>5}  {_fmt(f.fat_g):>5}")
    print(f"{len(foods)} food(s)")
    return 0


# ---------------------------------------------------------------------------
# argument parsing
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meal-log",
        description="Nutrition / meal-logging CLI tracker (stdlib only).")
    parser.add_argument(
        "--data-dir", default=DEFAULT_DATA_DIR,
        help="directory holding log.json and settings.json "
             "(default: %(default)s)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("add", help="log a meal entry")
    p.add_argument("--food", help="food name from the built-in database")
    p.add_argument("--custom", help="name of a custom food (with --protein/--carbs/--fat per 100 g)")
    p.add_argument("--grams", type=float, required=True, help="portion size in grams")
    p.add_argument("--meal", default="lunch", choices=MEAL_TYPES,
                   help="meal type (default: lunch)")
    p.add_argument("--date", help="date YYYY-MM-DD (default: today)")
    p.add_argument("--protein", type=float, help="custom food: protein g per 100 g")
    p.add_argument("--carbs", type=float, help="custom food: carbs g per 100 g")
    p.add_argument("--fat", type=float, help="custom food: fat g per 100 g")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("list", help="list logged entries")
    p.add_argument("--date", help="only entries from this date (YYYY-MM-DD)")
    p.add_argument("--meal", choices=MEAL_TYPES, help="only this meal type")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("summary", help="daily totals vs targets")
    p.add_argument("--date", help="date YYYY-MM-DD (default: today)")
    p.set_defaults(func=cmd_summary)

    p = sub.add_parser("targets", help="view or set daily targets")
    p.add_argument("--kcal", dest="calories_kcal", type=float, help="daily calorie target")
    p.add_argument("--protein", dest="protein_g", type=float, help="daily protein target (g)")
    p.add_argument("--carbs", dest="carbs_g", type=float, help="daily carbs target (g)")
    p.add_argument("--fat", dest="fat_g", type=float, help="daily fat target (g)")
    p.set_defaults(func=cmd_targets)

    p = sub.add_parser("weekly", help="per-day totals for the last N days")
    p.add_argument("--end-date", help="last day of the window, YYYY-MM-DD (default: today)")
    p.add_argument("--days", type=int, default=7, help="window length in days (default: 7)")
    p.set_defaults(func=cmd_weekly)

    p = sub.add_parser("export", help="export the log as CSV or JSON")
    p.add_argument("--format", choices=("csv", "json"), default="csv",
                   help="export format (default: csv)")
    p.add_argument("--out", help="output file (default: stdout)")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("foods", help="list / search the built-in food database")
    p.add_argument("--search", help="substring to search food names for")
    p.add_argument("--category", help="only foods in this category")
    p.set_defaults(func=cmd_foods)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = LogStore(os.path.expanduser(args.data_dir))
    db = FoodDatabase()
    try:
        return args.func(args, store, db)
    except (ValidationError, UnknownFoodError) as exc:
        return _error(str(exc))
    except OSError as exc:
        return _error(f"cannot access data files: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
