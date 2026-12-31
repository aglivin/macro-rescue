import json
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook
from typer.testing import CliRunner

from macro_rescue.cli import app

sys.path.append(str(Path(__file__).parent / "report"))

from report_fakes import install, project, quarter


@pytest.fixture
def engine(monkeypatch, tmp_path):
    project(tmp_path)
    monkeypatch.chdir(tmp_path)
    return install(monkeypatch)


def invoke(*args):
    return CliRunner().invoke(app, [str(a) for a in args])


def watch(inbox="inbox", out="outbox"):
    return invoke("watch", inbox, "--out", out, "--once", "--settle", "0")


def reports(tmp_path):
    return sorted(p.name for p in (tmp_path / "outbox").glob("*.xlsx"))


def test_help_is_english():
    text = invoke("--help").stdout
    for name in ("read-macro", "run", "compare", "evaluate", "watch", "export-site", "record"):
        assert name in text


def test_watch_waits_and_names_missing_files(engine, tmp_path):
    quarter(tmp_path / "inbox" / "2026-Q4", skip=("online_sujets.csv",))
    result = watch()
    assert result.exit_code == 0
    assert "online_sujets.csv" in result.stdout
    assert reports(tmp_path) == []


def test_watch_processes_each_content_once_and_moves_nothing(engine, tmp_path):
    folder = quarter(tmp_path / "inbox" / "2026-Q4")
    assert watch().exit_code == 0
    assert "bereits" in watch().stdout
    assert reports(tmp_path) == ["Werbecontrolling_2026-Q4.xlsx"]
    assert len(engine.calls) == 1
    assert len(list(folder.iterdir())) == 5
    (folder / "auftraege.csv").write_bytes(b"new")
    watch()
    assert reports(tmp_path) == [
        "Werbecontrolling_2026-Q4.xlsx",
        "Werbecontrolling_2026-Q4_2.xlsx",
    ]


def test_watch_survives_a_broken_file(engine, tmp_path):
    broken = quarter(tmp_path / "inbox" / "2026-Q3")
    (broken / "auftraege.csv").write_bytes(b"broken")
    quarter(tmp_path / "inbox" / "2026-Q4")
    result = watch()
    assert result.exit_code == 0
    assert "Spalte Netto fehlt" in result.stdout
    assert "Traceback" not in result.stdout
    assert reports(tmp_path) == ["Werbecontrolling_2026-Q4.xlsx"]


def test_watch_accepts_the_quarter_folder_itself(engine, tmp_path):
    quarter(tmp_path / "2026-Q4")
    watch("2026-Q4")
    assert reports(tmp_path) == ["Werbecontrolling_2026-Q4.xlsx"]


def test_watch_waits_while_a_file_still_grows(engine, tmp_path, monkeypatch):
    folder = quarter(tmp_path / "inbox" / "2026-Q4")

    def grow(seconds):
        with (folder / "auftraege.csv").open("ab") as handle:
            handle.write(b"more")

    monkeypatch.setattr("macro_rescue.report.watch.time.sleep", grow)
    watch()
    assert reports(tmp_path) == []


def test_run_writes_report_with_rules(engine, tmp_path):
    result = invoke("run", "data/2026-Q4", "--out", "bericht.xlsx")
    assert result.exit_code == 0, result.stdout
    assert load_workbook(tmp_path / "bericht.xlsx")["Regeln"].max_row > 2
    assert "Auffälligkeiten" in result.stdout
    assert engine.calls[0][3][0] == "resolver"


def test_run_without_llm_passes_no_resolver(engine):
    assert invoke("run", "data/2026-Q4", "--llm", "off").exit_code == 0
    assert engine.calls[0][3] is None


def test_run_reports_errors_in_german_without_traceback(engine, tmp_path):
    (tmp_path / "data" / "2026-Q4" / "auftraege.csv").write_bytes(b"broken")
    result = invoke("run", "data/2026-Q4")
    assert result.exit_code == 1
    assert "Fehler" in result.stdout
    assert "Spalte Netto fehlt" in result.stdout
    missing = invoke("run", "data/2030-Q1")
    assert missing.exit_code == 1
    assert "auftraege.csv" in missing.stdout


def test_read_macro_compare_evaluate_export_record(engine, tmp_path):
    read = invoke("read-macro", "--out", "rules.json")
    assert read.exit_code == 0, read.stdout
    assert len(json.loads((tmp_path / "rules.json").read_text())) == 2
    compared = invoke("compare", "data/2026-Q4")
    assert compared.exit_code == 0, compared.stdout
    assert "4 von 4 Feldern gleich mit dem Makro, 0 anders" in compared.stdout
    assert "R01" in compared.stdout
    evaluated = invoke("evaluate", "data/2026-Q4")
    assert evaluated.exit_code == 0, evaluated.stdout
    assert "macro" in evaluated.stdout
    assert invoke("export-site", "out").exit_code == 0
    assert (tmp_path / "out" / "cells.json").exists()
    recorded = invoke("record")
    assert recorded.exit_code == 0, recorded.stdout
