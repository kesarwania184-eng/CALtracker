import json
from pathlib import Path

from tools.import_csv import build_dataset, main

HEADER = "id,name,aliases,prep,kcal,protein_g,carbs_g,fat_g,fiber_g,unit_grams,source\n"
GOOD = "lentil_raw,lentils raw,masoor dal;red lentils,raw,352,24,63,1.1,11,cup:192,Example Source 2024\n"


def write(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "foods.csv"
    p.write_text(HEADER + body, encoding="utf-8")
    return p


def test_valid_csv_builds_dataset(tmp_path):
    ds, errors, _ = build_dataset(write(tmp_path, GOOD), "t-0.1", "n")
    assert not errors and ds["dataset_version"] == "t-0.1"
    item = ds["ingredients"][0]
    assert item["aliases"] == ["masoor dal", "red lentils"] and item["unit_grams"] == {"cup": 192.0} and item["source"]


def test_missing_value_is_an_error_not_filled(tmp_path):
    bad = "x_raw,x,,raw,100,,20,1,2,,Src\n"
    ds, errors, _ = build_dataset(write(tmp_path, bad), "t", "n")
    assert ds is None and "protein_g is missing" in errors[0]


def test_missing_source_and_bad_units_rejected(tmp_path):
    ds, errors, _ = build_dataset(write(tmp_path, "a,A,,raw,1,1,1,1,1,,\nb,B,,raw,1,1,1,1,1,glass:5,S\n"), "t", "n")
    assert ds is None and len(errors) == 2


def test_duplicate_ids_and_skip_invalid(tmp_path):
    body = GOOD + GOOD + "bad,Bad,,raw,abc,1,1,1,1,,S\n"
    ds, errors, _ = build_dataset(write(tmp_path, body), "t", "n")
    assert ds is None and len(errors) == 2
    ds, errors, _ = build_dataset(write(tmp_path, body), "t", "n", skip_invalid=True)
    assert len(ds["ingredients"]) == 1 and len(errors) == 2


def test_energy_and_alias_warnings(tmp_path):
    body = GOOD + "odd,odd food,red lentils,raw,900,1,1,1,1,,S\n"
    _, _, warnings = build_dataset(write(tmp_path, body), "t", "n")
    assert any("differs a lot" in w for w in warnings) and any("used by both" in w for w in warnings)


def test_cli_writes_file_and_backs_up(tmp_path):
    out = tmp_path / "out.json"
    out.write_text("{}")
    assert main([str(write(tmp_path, GOOD)), "--version", "v1", "--out", str(out)]) == 0
    assert json.loads(out.read_text())["ingredients"][0]["id"] == "lentil_raw"
    assert out.with_suffix(".json.bak").exists()
    assert main([str(write(tmp_path, "bad,,,,,,,,,,\n")), "--version", "v1", "--out", str(out)]) == 1


def test_bundled_csvs_import_cleanly():
    for name, minimum in (("data/foods_starter.csv", 15), ("data/foods.csv", 90)):
        ds, errors, _ = build_dataset(Path(name), "x", "n")
        assert not errors and len(ds["ingredients"]) >= minimum
