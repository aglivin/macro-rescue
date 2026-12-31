import json

from report_fakes import install, project

from macro_rescue.report import compare, site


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
    run = load("run.json")
    assert run["model"] == "gpt-5.4-mini"
    assert (run["llm_calls"], run["tokens_in"], run["tokens_out"]) == (2, 20, 6)
    assert run["rows_read"] == {"2026-Q3": {"auftraege.csv": 12}, "2026-Q4": {"auftraege.csv": 12}}
