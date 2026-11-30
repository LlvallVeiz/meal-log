# meal-log

A small nutrition / meal-logging CLI tracker written in Python — standard
library only, no external dependencies.

Log what you eat, see the day's calories and macros, compare them against
your daily targets, review the last 7 days, and export everything as CSV
or JSON. Data is stored as plain JSON files in a directory you choose
(default `~/.meal-log/`), so it is easy to inspect, back up, or move.

> **Note:** all food values are approximate reference values, not medical
> advice. If you need exact nutrition data for a medical condition, use
> USDA FoodData Central or consult a dietitian.

## Quick start

```bash
# No installation needed — run it from the repo root:
python -m meal_log --help

# Or install it (creates the `meal-log` command):
pip install .
meal-log --help
```

## Commands

### `add` — log a meal entry

```bash
# A food from the built-in database (name is case-insensitive):
meal-log add --food "Cooked white rice" --grams 200 --meal lunch
# Added [a1b2c3d4] 2026-11-30 lunch: Cooked white rice — 200 g, 252 kcal (P 5.4 g, C 56 g, F 0.6 g)

# A custom food — give its macros per 100 g and meal-log computes the calories:
meal-log add --custom "Homemade soup" --grams 250 --meal dinner \
    --protein 4 --carbs 8 --fat 3
# Added [...] 2026-11-30 dinner: Custom: Homemade soup — 250 g, 187.5 kcal (...)

# Log for a different date (default is today):
meal-log add --food Banana --grams 120 --meal breakfast --date 2026-11-29
```

Meal types: `breakfast`, `lunch`, `dinner`, `snack`.

### `list` — show logged entries

```bash
meal-log list                      # everything, newest last
meal-log list --date 2026-11-30    # only that day
meal-log list --meal dinner        # only dinners
```

### `summary` — one day at a glance

```bash
meal-log summary                   # today
meal-log summary --date 2026-11-30
```

Example output:

```
Summary for 2026-11-30 (3 entries)
  Calories: 506 kcal
  Protein:  37.5 g
  Carbs:    78.8 g
  Fat:      4.5 g
  Macro split (by calories): protein 29.7%, carbs 62.3%, fat 8%
  vs daily targets:
    Calories  506 / 2000 kcal — 1494 kcal remaining
    Protein   37.5 / 50 g — 12.5 g remaining
    Carbs     78.8 / 275 g — 196.2 g remaining
    Fat       4.5 / 67 g — 62.5 g remaining
```

### `targets` — view or change daily targets

```bash
meal-log targets                       # show current targets
meal-log targets --kcal 2200 --protein 90 --carbs 250 --fat 70
```

Targets are saved in `settings.json` inside the data directory.

### `weekly` — the last 7 days

```bash
meal-log weekly                        # ending today
meal-log weekly --end-date 2026-11-30 --days 7
```

Shows per-day totals, daily averages (over the whole 7-day window,
including days with no entries), and the highest/lowest-calorie logged day.

### `export` — dump the log

```bash
meal-log export --format csv --out meals.csv
meal-log export --format json --out meals.json
meal-log export --format csv            # prints to stdout
```

### `foods` — browse the built-in database

```bash
meal-log foods                          # all 50 foods
meal-log foods --search rice            # substring search
meal-log foods --category fish          # one category
```

## How the numbers work

### Atwater factors

Calories are computed from macros with the **Atwater general factors**,
the standard system used on food labels worldwide:

| Macro | kcal per gram |
|-------|--------------:|
| Protein | 4 |
| Carbohydrates | 4 |
| Fat | 9 |

So a food with 10 g protein, 20 g carbs and 5 g fat per 100 g has
4·10 + 4·20 + 9·5 = **165 kcal** per 100 g, and a 200 g portion has
double: 330 kcal, 20 g protein, 40 g carbs, 10 g fat.

Every food in the built-in database follows this rule: its stored calorie
value is the Atwater result of its stored macros, rounded to the nearest
whole kcal. That means the calorie total of a day always agrees with the
sum of its macros, and the macro split percentages always add up to 100 %.

### The built-in food database

`meal_log/data/foods.json` ships with **50 common foods** across 10
categories: grains, meat, fish, eggs & dairy, vegetables, fruit, drinks
and snacks. Values are per 100 g and modelled on USDA FoodData Central
reference values, rounded sensibly; where USDA's published calories and
the Atwater calculation differ slightly (USDA uses food-specific factors
for some items), the Atwater-consistent value is stored so the database
stays internally consistent.

### Default daily targets

| Target | Default | Basis |
|--------|--------:|-------|
| Calories | 2000 kcal | standard 2,000 kcal reference diet |
| Protein | 50 g | FDA Daily Value for a 2,000 kcal diet |
| Carbs | 275 g | FDA Daily Value for a 2,000 kcal diet |
| Fat | 67 g | ≈ 30 % of energy from fat (common reference range) |

These are generic reference values, not personal recommendations.
Change them any time with `meal-log targets`.

## Data files

By default everything lives in `~/.meal-log/`:

- `log.json` — the meal entries (one JSON object per entry)
- `settings.json` — your daily targets

Pass `--data-dir <path>` (before the subcommand) to use a different
directory — useful for testing, or for keeping separate logs:

```bash
meal-log --data-dir /tmp/my-log add --food Banana --grams 100
```

## Development

```bash
python -m unittest discover -s tests -v   # run the test suite
python -m meal_log --help                 # try the CLI
```

The test suite covers the Atwater math, macro-split percentages, daily
and weekly summaries, storage round-trips, CSV export shape, input
validation, and a subprocess smoke test of the real CLI commands.

## Project layout

```
meal-log/
├── README.md
├── pyproject.toml            # packaging (stdlib only; `meal-log` entry point)
├── meal_log/
│   ├── __init__.py
│   ├── __main__.py           # `python -m meal_log`
│   ├── cli.py                # argparse CLI (add/list/summary/targets/weekly/export/foods)
│   ├── foods.py              # built-in food database (lookup, search, portions)
│   ├── nutrition.py          # Atwater math, daily + weekly summaries
│   ├── store.py              # JSON log + settings storage, validation
│   └── data/
│       └── foods.json        # 50 foods, per-100 g values
└── tests/
    ├── test_nutrition.py     # calorie/macro math, summaries, weekly rollups
    ├── test_store.py         # database, storage round-trip, validation, CSV
    └── test_cli.py           # CLI behaviour + subprocess smoke test
```

## License

MIT.
