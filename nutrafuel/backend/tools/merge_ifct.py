"""Merge IFCT 2017 (Indian Food Composition Tables) into data/foods.csv.

Run from the backend folder, AFTER tools.merge_food_csv:
    python -m tools.merge_food_csv
    python -m tools.merge_ifct
    python -m tools.import_csv data/foods.csv --version user-0.2

What it does (nothing is invented; every change is printed):
  * Foods listed in REPLACE keep their id, name, aliases and household units, but their numbers and
    source become IFCT values (IFCT is measured Indian data; the old values were illustrative).
  * Every other IFCT food is added as a new row with id ifct_<code>.
  * Numbered sub-varieties (e.g. "Brinjal-7") are dropped when IFCT also gives an "all varieties" row.
  * Hindi/English local names become aliases, but any alias that more than one food would use is dropped
    and listed for review, so matching stays exact and never ambiguous by accident.
  * IFCT gives energy as 0 for oils and ghee. For those, kcal = 9 x fat (Atwater) and the source says so.
Safe to run more than once.
"""
import csv
import re
from pathlib import Path

COMP = Path("data/source/ifct/ifct2017_compositions.csv")
FOODS = Path("data/foods.csv")
COLS = ["id", "name", "aliases", "prep", "kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "unit_grams", "source"]
KJ_PER_KCAL = 4.184

# Existing food id -> IFCT code. Only same-food, same-form matches (raw to raw).
REPLACE = {
    "rice_white_raw": "A015", "wheat_flour": "A019", "toor_dal_raw": "B021", "moong_dal_raw": "B010",
    "chickpeas_raw": "B002", "paneer": "L003", "milk_whole": "L002", "potato_raw": "F006",
    "onion_raw": "G017", "tomato_raw": "D076", "mustard_oil": "T006", "ghee": "T013",
    "turmeric_powder": "G033", "cumin_seeds": "G025", "almonds": "H001", "cashew_nuts": "H005",
}
# Spelling clean-ups for the names we show (IFCT typos).
NAME_FIX = {"Egg, poultry, omlet": "Egg, poultry, omelette", "Egg, country hen, omlet": "Egg, country hen, omelette",
            "Egg, duck, whole, omlet": "Egg, duck, whole, omelette", "Egg, quial, whole, raw": "Egg, quail, whole, raw",
            "Egg, quial, whole, boiled": "Egg, quail, whole, boiled", "Cashew nut": "Cashew nut"}
COOKED = re.compile(r"boiled|omel?et|roasted|fried", re.I)
SKIP_ALIASES = {"", "-"}

# ---- Reviewed alias layer (edit freely; this is the "reviewed aliases" rule from the PRD) ----
# Everyday names that IFCT's own local-name lists do not give. Keys are IFCT codes, or an existing food id.
# A name listed on several foods is intentional: the app then shows "ambiguous" and asks the user to pick.
CURATED_ADD = {
    "B018": ["rajma", "rajmah"], "B019": ["rajma", "rajmah"], "B020": ["rajma", "rajmah"],
    "B005": ["lobia"], "B006": ["lobia"],
    "C020": ["methi"], "G026": ["methi", "methi dana"],
    "G009": ["coriander", "dhania patta", "dhaniya patta"], "G024": ["coriander"],
    "G011": ["garlic", "lahsun"], "G014": ["ginger"], "G031": ["black pepper", "pepper", "kali mirch"],
    "G023": ["clove", "cloves", "laung"], "G020": ["cardamom", "green cardamom", "elaichi"],
    "G021": ["black cardamom"],
    "G022": ["red chilli", "dry red chilli", "red chilli powder", "chilli powder", "lal mirch"],
    "G008": ["green chilli", "green chillies", "hari mirch"], "G010": ["kadi patta"], "G016": ["mint", "pudina"],
    "I001": ["jaggery", "gur"], "A022": ["sooji", "suji", "rava", "semolina"],
    "M001": ["egg", "eggs"], "M004": ["boiled egg"], "C033": ["palak"],
    "H007": ["coconut", "fresh coconut", "nariyal"], "H006": ["dry coconut", "copra"], "H013": ["rai"],
    "yogurt": ["curd", "dahi"], "bananas": ["banana"],
}
# Local names in IFCT's lists that would mislead (e.g. horseradish is not drumstick).
CURATED_REMOVE = {"horseradish", "horseradish leaves", "groats", "meth", "ling"}
# Foods with zero energy-yielding nutrients by definition (no measured source needed).
MANUAL_ROWS = [
    {"id": "salt", "name": "salt", "aliases": "table salt;namak", "prep": "raw", "kcal": "0", "protein_g": "0", "carbs_g": "0",
     "fat_g": "0", "fiber_g": "0", "unit_grams": "", "source": "zero by definition: salt (sodium chloride) has no calories, protein, carbs, fat or fibre"},
    {"id": "water", "name": "water", "aliases": "paani", "prep": "raw", "kcal": "0", "protein_g": "0", "carbs_g": "0",
     "fat_g": "0", "fiber_g": "0", "unit_grams": "", "source": "zero by definition: plain water has no calories, protein, carbs, fat or fibre"},
]
QUARANTINED: list[tuple] = []  # rows whose energy disagrees with protein/carbs/fat; not imported, listed for manual check


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def col(row: dict, suffix: str) -> str:
    return next(v for k, v in row.items() if k.endswith("; " + suffix))


def local_aliases(lang: str) -> list[str]:
    """'A. Jeera; H. Jira; E. Cumin seeds; Tam. Jeerakam' -> ['jira', 'cumin seeds'] (Hindi and English only)."""
    out = []
    for part in lang.split(";"):
        m = re.match(r"\s*(H|E)\.\s*(.+?)\s*$", part)
        if m:
            for piece in re.split(r",|/", m.group(2)):
                a = norm(re.sub(r"\(.*?\)", "", piece)).strip(" .")
                if a and a not in SKIP_ALIASES and len(a) >= 3:
                    out.append(a)
    return out


def ifct_rows() -> list[dict]:
    raw = list(csv.DictReader(open(COMP, newline="", encoding="utf-8")))
    aggregate_base = {re.sub(r"\s*-\s*all varieties$", "", col(r, "name")) for r in raw if col(r, "name").endswith("all varieties")}
    rows = []
    for r in raw:
        code, name = col(r, "code"), col(r, "name").strip()
        base = re.sub(r"\s*-?\s*\d+$", "", name)
        if re.search(r"-\s*\d+$", name) and base in aggregate_base:
            continue  # numbered sub-variety; the "all varieties" row represents it
        if name.endswith("all varieties"):
            name = re.sub(r"\s*-\s*all varieties$", "", name)
        kj, fat = float(col(r, "enerc")), float(col(r, "fatce"))
        note = f"kcal = kJ/{KJ_PER_KCAL:g}"
        fat_txt = col(r, "fatce")
        if fat > 100:  # a rounding artefact in a few pure-fat rows; a food cannot be more than 100% fat
            fat, fat_txt, note = 100.0, "100", note + "; fat 100.01 in IFCT capped at 100"
        if kj == 0 and fat > 0:
            kcal, note = 9 * fat, "kcal derived as 9 x fat (IFCT lists no energy for oils/fats)" + ("; fat 100.01 in IFCT capped at 100" if fat_txt == "100" and float(col(r, "fatce")) > 100 else "")
        else:
            kcal = kj / KJ_PER_KCAL
        name = NAME_FIX.get(name, name)
        est = 4 * float(col(r, "protcnt")) + 4 * float(col(r, "choavldf")) + 9 * fat
        if abs(kcal - est) > max(30, 0.25 * kcal):
            QUARANTINED.append((code, name, round(kcal, 1), round(est)))
            continue
        rows.append({
            "code": code, "name": name, "group": col(r, "grup"), "prep": "cooked" if COOKED.search(name) else "raw",
            "kcal": round(kcal, 1), "protein_g": col(r, "protcnt"), "carbs_g": col(r, "choavldf"),
            "fat_g": fat_txt, "fiber_g": col(r, "fibtg"), "aliases": local_aliases(col(r, "lang")),
            "source": f"IFCT 2017, ICMR-NIN Hyderabad, food code {code}; per 100 g edible portion; {note}; "
                      "licence for reuse not yet confirmed with NIN",
        })
    return rows


def main() -> None:
    existing = list(csv.DictReader(open(FOODS, newline="", encoding="utf-8")))
    by_id = {r["id"]: r for r in existing if not r["id"].startswith("ifct_")}
    base = [r for r in existing if not r["id"].startswith("ifct_")]
    ifct = {r["code"]: r for r in ifct_rows()}

    replaced, added, missing = [], [], []
    extra_aliases: dict[str, list[str]] = {}
    used_codes = set()
    plan = dict(REPLACE)
    name_to_id = {norm(r["name"]): r["id"] for r in base}
    auto = []
    for code, src in ifct.items():
        hit = name_to_id.get(norm(src["name"]))
        if hit and hit not in plan and code not in plan.values():
            plan[hit] = code
            auto.append((hit, code))
    for fid, code in plan.items():
        if fid not in by_id or code not in ifct:
            missing.append((fid, code))
            continue
        row, src = by_id[fid], ifct[code]
        old = tuple(row[k] for k in ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g"))
        for k in ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g"):
            row[k] = src[k]
        row["source"] = src["source"]
        row["prep"] = src["prep"]
        extra_aliases[fid] = [a for a in src["aliases"] if a != norm(row["name"])]
        replaced.append((fid, code, old, tuple(row[k] for k in ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g"))))
        used_codes.add(code)

    new = []
    for code, src in ifct.items():
        if code in used_codes:
            continue
        new.append({"id": f"ifct_{code.lower()}", "name": src["name"], "aliases": src["aliases"], "prep": src["prep"],
                    **{k: src[k] for k in ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g")},
                    "unit_grams": "", "source": src["source"]})

    # Names and aliases already taken by existing rows, and aliases claimed by 2+ new rows, are not reused.
    taken: dict[str, str] = {}
    for r in base:
        for k in [r["name"], *[a for a in r["aliases"].split(";") if a]]:
            taken.setdefault(norm(k), r["id"])
    claims: dict[str, set[str]] = {}   # alias -> rows that want it
    canon: dict[str, set[str]] = {}    # canonical name -> new rows using it
    for r in new:
        canon.setdefault(norm(r["name"]), set()).add(r["id"])
        for k in set(map(norm, r["aliases"])):
            claims.setdefault(k, set()).add(r["id"])
    for fid, al in extra_aliases.items():
        for k in set(al):
            claims.setdefault(k, set()).add(fid)
    all_names = {**{norm(r["name"]): r["id"] for r in base}, **{k: next(iter(v)) for k, v in canon.items() if len(v) == 1}}
    dropped, renamed = [], []
    for fid, al in extra_aliases.items():
        row = by_id[fid]
        have = [a for a in row["aliases"].split(";") if a]
        keep = []
        for a in dict.fromkeys(al):
            if a in have:
                continue
            if (a in taken and taken[a] != fid) or (a in all_names and all_names[a] != fid) or len(claims.get(a, set())) > 1:
                dropped.append((a, fid))
            else:
                keep.append(a)
        row["aliases"] = ";".join(have + keep)
    for r in new:
        if norm(r["name"]) in taken or len(canon[norm(r["name"])]) > 1:
            renamed.append((r["name"], r["id"], taken.get(norm(r["name"]), "another IFCT row")))
            r["name"] = f"{r['name']} (IFCT {r['id'][5:].upper()})"
        keep = []
        for a in dict.fromkeys(r["aliases"]):
            if a == norm(r["name"]):
                continue
            if a in taken or (a in all_names and all_names[a] != r["id"]) or len(claims.get(a, set())) > 1:
                dropped.append((a, r["id"]))
            else:
                keep.append(a)
        r["aliases"] = ";".join(keep)
        added.append(r["name"])

    # Reviewed alias layer + manual zero-nutrient rows
    code_to_id = {**{c: f for f, c in plan.items()}}
    everything = {r["id"]: r for r in base + new}
    for r in everything.values():
        r["aliases"] = ";".join(a for a in r["aliases"].split(";") if a and a not in CURATED_REMOVE)
    curated_notes = []
    for key, adds in CURATED_ADD.items():
        fid = code_to_id.get(key) or (f"ifct_{key.lower()}" if f"ifct_{key.lower()}" in everything else key)
        if fid not in everything:
            curated_notes.append(f"  CURATED target not found: {key}")
            continue
        r = everything[fid]
        have = [a for a in r["aliases"].split(";") if a]
        for a in adds:
            if norm(a) == norm(r["name"]) or a in have:
                continue
            clash = [o["id"] for o in everything.values() if o["id"] != fid and norm(o["name"]) == a]
            if clash:
                curated_notes.append(f"  CURATED alias '{a}' for {fid} equals the name of {clash[0]}; skipped")
                continue
            have.append(a)
        r["aliases"] = ";".join(have)
    manual = [m for m in MANUAL_ROWS if m["id"] not in everything and norm(m["name"]) not in taken]

    with open(FOODS, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(base + new + manual)

    print(f"Replaced {len(replaced)} illustrative/Kaggle foods with IFCT values, added {len(added)} IFCT foods "
          f"(total {len(base) + len(new)}).")
    for fid, code, old, nw in replaced:
        big = abs(float(nw[0]) - float(old[0])) > 0.3 * max(float(old[0]), 1)
        print(f"  REPLACED {fid} <- {code}: kcal/P/C/F/fibre {old} -> {nw}" + ("   <-- REVIEW: kcal changed by >30%" if big else ""))
    for n in curated_notes:
        print(n)
    print(f"  Added {len(manual)} zero-nutrient rows (salt, water) and the reviewed alias list ({len(CURATED_ADD)} entries).")
    for code, name, kcal, est in QUARANTINED:
        print(f"  NOT IMPORTED {code} {name}: IFCT energy gives {kcal} kcal but protein/carbs/fat suggest ~{est}. Check the book, then add it by hand.")
    for fid, code in auto:
        print(f"  (auto: exact same name as existing row, so IFCT replaced it) {fid} <- {code}")
    for fid, code in missing:
        print(f"  NOT FOUND {fid} / {code}")
    for name, fid, other in renamed:
        print(f"  RENAMED  {fid}: name '{name}' clashed with {other}")
    print(f"  Dropped {len(dropped)} aliases that clash with another food (review if you want any back):")
    for a, fid in dropped[:60]:
        print(f"    '{a}' ({fid})")
    if len(dropped) > 60:
        print(f"    ... and {len(dropped) - 60} more")


if __name__ == "__main__":
    main()
