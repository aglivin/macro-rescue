import json
import re
from pathlib import Path

import pytest
from report_fakes import install, project

from macro_rescue.report import compare, site
from macro_rescue.report.sheets import button_cells, workbook_view

ROOT = Path(__file__).parents[2]


def test_attribution_reconciles_with_overlap_and_combination(monkeypatch, tmp_path):
    engine = install(monkeypatch)
    project(tmp_path)
    runs = compare.fix_runs(engine.run, tmp_path / "data" / "2026-Q4")
    proof = {"cells": 4, "equal": 4, "different": 0, "examples": []}
    summary = compare.comparison({"2026-Q4": runs}, {"2026-Q4": proof})
    assert summary["periods"] == [{"period": "2026-Q4", "cells": 4, "equal": 4, "different": 0}]
    assert compare.comparison({"2026-Q4": runs})["periods"] == []
    counts = {f["rule"]: f["cells_changed"] for f in summary["fixes"]}
    assert counts == {
        "R01": 1,
        "R03": 0,
        "M01": 0,
        "R08": 0,
        "R11": 0,
        "overlap": 1,
        "combined": 1,
    }
    assert sum(counts.values()) == summary["total_changed"] == 3
    first = summary["fixes"][0]
    assert first["example"]["key"]["kw"] == 41
    assert first["example"]["before"]["agency"] == 10.0
    assert first["example"]["after"]["agency"] == 20.0
    assert [c["key"]["kw"] for c in first["cells"]] == [41]
    assert summary["fixes"][-2]["cells"][0]["rules"] == ["R01", "R03"]


def test_cell_only_on_one_side_counts_as_changed():
    from report_fakes import cell

    one = cell("Tarkona", "TV", 41, 1.0)
    assert list(compare.changed_keys((one,), ())) == [one.key]
    assert compare.changed_keys((one,), (one,)) == []


def test_export_writes_all_site_files(monkeypatch, tmp_path):
    install(monkeypatch)
    project(tmp_path)
    target = tmp_path / "site" / "data"
    site.export(target, root=tmp_path)
    load = lambda name: json.loads((target / name).read_text(encoding="utf-8"))  # noqa: E731
    assert load("legacy.json")["sheets"][0]["visibility"] == "veryHidden"
    assert [r["id"] for r in load("rules.json")] == ["R01", "R07"]
    assert load("comparison.json")["total_changed"] == 6
    assert set(load("cells.json")["2026-Q3"]) == {"legacy", "corrected"}
    assert load("findings.json")["2026-Q4"][0]["id"] == "F2"
    assert load("brands.json")["evaluation"][0]["method"] == "macro"
    quality = load("quality.json")
    assert quality["periods"]["2026-Q3"]["on_review_list"] == 1
    assert (quality["cells"], quality["macro_wrong"], quality["corrected_wrong"]) == (8, 6, 4)
    assert quality["on_review_list"] == 2
    run = load("run.json")
    assert run["model"] == "gpt-5.4-mini"
    assert (run["llm_calls"], run["tokens_in"], run["tokens_out"]) == (2, 20, 6)
    assert run["rows_read"] == {"2026-Q3": {"auftraege.csv": 12}, "2026-Q4": {"auftraege.csv": 12}}


def test_committed_site_data_is_what_export_site_writes(tmp_path):
    site.export(tmp_path, root=ROOT)
    committed = ROOT / "site" / "data"
    names = sorted(path.name for path in tmp_path.iterdir())
    assert names == sorted(path.name for path in committed.glob("*.json"))
    for name in names:
        fresh, stored = (
            json.loads((folder / name).read_text(encoding="utf-8"))
            for folder in (tmp_path, committed)
        )
        if name == "run.json":
            assert fresh.pop("seconds").keys() == stored.pop("seconds").keys()
        assert fresh == stored, f"{name}: run `uv run macro-rescue export-site` and commit"


def test_export_needs_the_macro_result(monkeypatch, tmp_path):
    install(monkeypatch)
    project(tmp_path)
    (tmp_path / "legacy" / "golden" / "2026-Q3.csv").unlink()
    with pytest.raises(FileNotFoundError, match="2026-Q3"):
        site.export(tmp_path / "out", root=tmp_path)
    assert not (tmp_path / "out").exists()


def test_workbook_view_shows_the_real_cells():
    view = workbook_view(ROOT / "legacy" / "Werbecontrolling_v7_final_NEU.xlsm")
    sheet = view["Abgleich"]
    assert [cell["text"] for cell in sheet["rows"][3]][:3] == ["Marke", "Medium", "KW"]
    assert sheet["rows"][4][3] == {"text": "18171", "number": True}
    assert sheet["row_count"] == 676
    fills = {row[7].get("fill") for row in sheet["rows"] if len(row) > 7}
    assert {"#00FF00", "#FFFF00", "#FF0000"} <= fills
    assert view["Tracking"]["rows"][1][1]["text"] == "01.07.2026"


def test_button_stands_where_the_file_has_it():
    places = button_cells(ROOT / "legacy" / "Werbecontrolling_v7_final_NEU.xlsm")
    assert places == {"AbgleichStarten": {"row": 4, "column": 5}}


def test_rules_show_the_proposal_and_the_decision():
    rules = {r["id"]: r for r in json.loads((ROOT / "site/data/rules.json").read_text("utf-8"))}
    assert rules["R03"]["model_title_de"] == "Sonderfall Brennhof"
    assert all(rule["title_de"] != rule["model_title_de"] for rule in rules.values())
    assert (rules["R03"]["model_kind"], rules["R03"]["kind"]) == ("rule", "mistake")
    assert rules["R10"]["proposals"] == []
    assert rules["R10"]["model_kind"] is None
    assert rules["R10"]["note"]


def test_the_note_of_the_person_exists_in_english():
    rules = json.loads((ROOT / "site/data/rules.json").read_text("utf-8"))
    assert [r["id"] for r in rules if bool(r["note"]) != bool(r["note_en"])] == []
    assert sum(bool(r["note_en"]) for r in rules) == 14


def test_every_text_of_the_site_data_exists_in_russian():
    load = lambda name: json.loads((ROOT / "site/data" / name).read_text("utf-8"))  # noqa: E731
    russian = re.compile("[а-яё]", re.IGNORECASE)
    for rule in load("rules.json"):
        for name in ("title", "what", "note", "model_title"):
            german = rule["note" if name == "note" else f"{name}_de"]
            assert bool(german) == bool(russian.search(rule[f"{name}_ru"])), (rule["id"], name)
    for fix in load("comparison.json")["fixes"]:
        assert russian.search(fix["title_ru"])
    for finding in (f for found in load("findings.json").values() for f in found):
        assert russian.search(finding["text_ru"])
    for example in load("brands.json")["examples"]:
        shown = example["method"] in ("llm", "review")
        assert bool(russian.search(example["reason_ru"])) == shown, example["text"]


def test_rules_agree_with_the_reader_score():
    rules = json.loads((ROOT / "site/data/rules.json").read_text("utf-8"))
    score = json.loads((ROOT / "docs/reader-score.json").read_text("utf-8"))
    run = score["Werbecontrolling"]["last_run"]
    proposed = {rule["id"] for rule in rules if rule["model_kind"]}
    judged = {rule["id"] for rule in rules if rule["model_kind"] == rule["kind"]}
    assert proposed == {*run["found"], *run["wrong_kind"]}
    assert judged == set(run["found"])


def test_every_wrong_light_of_the_new_process_is_on_the_review_list():
    quality = json.loads((ROOT / "site/data/quality.json").read_text("utf-8"))
    assert quality["on_review_list"] == quality["corrected_wrong"] < quality["macro_wrong"]


def test_only_recordings_used_by_the_demo_are_counted():
    run = json.loads((ROOT / "site/data/run.json").read_text("utf-8"))
    files = [*(ROOT / "recordings").glob("rule_*"), *(ROOT / "recordings").glob("brand_*")]
    assert run["llm_calls"] == len(files)
    assert run["tokens_in"] == sum(json.loads(f.read_text("utf-8"))["tokens_in"] for f in files)
