"""Build data/ingredients.json from a CSV you control.

Usage (from the backend folder):
    python -m tools.import_csv data/foods.csv --version mydata-0.1

Strict by default: any invalid row stops the import and nothing is written.
Missing values are reported, never filled in. Use --skip-invalid to drop bad rows instead.
"""
import argparse
import csv
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

NUTRIENTS = ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g")
REQUIRED = ("id", "name", "prep", "source", *NUTRIENTS)
HOUSEHOLD_UNITS = ("tsp", "tbsp", "cup", "piece")
DEFAULT_NOTICE = "Values come from the sources named per food. Review licensing before public use."


def _num(raw: str, field: str, limit: float) -> float:
    if raw is None or not raw.strip():
        raise ValueError(f"{field} is missing (values are never filled in automatically)")
    try:
        v = float(raw)
    except ValueError:
        raise ValueError(f"{field} '{raw}' is not a number") from None
    if not 0 <= v <= limit:
        raise ValueError(f"{field} {v:g} is outside 0 to {limit:g} per 100 g")
    return v


def _unit_grams(raw: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for part in (raw or "").split(";"):
        if not part.strip():
            continue
        unit, _, val = part.partition(":")
        unit = unit.strip().lower()
        if unit not in HOUSEHOLD_UNITS:
            raise ValueError(f"unit_grams: unknown unit '{unit}' (allowed: {', '.join(HOUSEHOLD_UNITS)})")
        try:
            g = float(val)
        except ValueError:
            raise ValueError(f"unit_grams: '{part.strip()}' should look like tbsp:14") from None
        if not 0 < g <= 2000:
            raise ValueError(f"unit_grams: {unit} {g:g} g is implausible")
        out[unit] = g
    return out


def parse_row(row: dict) -> dict:
    fid = (row.get("id") or "").strip()
    if not re.fullmatch(r"[a-z0-9_]+", fid):
        raise ValueError("id must be lowercase letters, digits and underscores")
    name = (row.get("name") or "").strip()
    if not name:
        raise ValueError("name is missing")
    source = (row.get("source") or "").strip()
    if not source:
        raise ValueError("source is missing (every food needs provenance)")
    item = {
        "id": fid,
        "name": name,
        "aliases": [a.strip() for a in (row.get("aliases") or "").split(";") if a.strip()],
        "prep": (row.get("prep") or "").strip() or "raw",
        "per_100g": {n: _num(row.get(n, ""), n, 900 if n == "kcal" else 100) for n in NUTRIENTS},
        "source": source,
    }
    ug = _unit_grams(row.get("unit_grams", ""))
    if ug:
        item["unit_grams"] = ug
    return item


def energy_warning(item: dict) -> str | None:
    p = item["per_100g"]
    est = 4 * p["protein_g"] + 4 * p["carbs_g"] + 9 * p["fat_g"]
    if abs(p["kcal"] - est) > max(30, 0.25 * p["kcal"]):
        return f"{item['id']}: kcal {p['kcal']:g} differs a lot from protein/carbs/fat estimate (~{est:.0f}). Please double-check."
    return None


def build_dataset(csv_path: Path, version: str, notice: str, skip_invalid: bool = False):
    errors, warnings, items, seen_ids, names = [], [], [], set(), {}
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            return None, [f"CSV is missing columns: {', '.join(missing)}"], warnings
        for line, row in enumerate(reader, start=2):
            try:
                item = parse_row(row)
                if item["id"] in seen_ids:
                    raise ValueError(f"duplicate id '{item['id']}'")
            except ValueError as e:
                errors.append(f"line {line}: {e}")
                continue
            seen_ids.add(item["id"])
            if (w := energy_warning(item)):
                warnings.append(f"line {line}: {w}")
            for key in [item["name"], *item["aliases"]]:
                k = re.sub(r"\s+", " ", key.lower())
                if k in names and names[k] != item["id"]:
                    warnings.append(f"line {line}: '{key}' is used by both {names[k]} and {item['id']}; users will be asked to choose.")
                names.setdefault(k, item["id"])
            items.append(item)
    if errors and not skip_invalid:
        return None, errors, warnings
    if not items:
        return None, errors + ["No valid foods found."], warnings
    dataset = {"dataset_version": version, "updated": date.today().isoformat(), "notice": notice, "ingredients": items}
    return dataset, errors, warnings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", type=Path)
    ap.add_argument("--version", required=True, help="dataset version label, e.g. mydata-0.1")
    ap.add_argument("--out", type=Path, default=Path("data/ingredients.json"))
    ap.add_argument("--notice", default=DEFAULT_NOTICE)
    ap.add_argument("--skip-invalid", action="store_true")
    a = ap.parse_args(argv)

    dataset, errors, warnings = build_dataset(a.csv, a.version, a.notice, a.skip_invalid)
    for w in warnings:
        print("WARNING:", w)
    for e in errors:
        print("ERROR:  ", e)
    if dataset is None:
        print("Nothing was written. Fix the errors above (or use --skip-invalid).")
        return 1
    if a.out.exists():
        shutil.copy(a.out, a.out.with_suffix(".json.bak"))
    a.out.write_text(json.dumps(dataset, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(dataset['ingredients'])} foods to {a.out} (version {a.version}). Skipped rows: {len(errors)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
