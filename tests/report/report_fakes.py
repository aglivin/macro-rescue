import sys
import types
from pathlib import Path

from macro_rescue.contracts import (
    BrandMatch,
    Cell,
    CellKey,
    Finding,
    Rule,
    RunResult,
    Skipped,
    SourceRef,
)
from macro_rescue.reader.review import ReviewedRule

FILES = (
    "mediaplan.xlsx",
    "auftraege.csv",
    "werbetracking.csv",
    "agentur_report.xlsx",
    "online_sujets.csv",
)
FIXES = frozenset({"R01", "R03", "M01", "R08", "R11"})

SOURCE = SourceRef("auftraege.csv", None, 7, "A7;Tarkona;TV")
SHEET_SOURCE = SourceRef("agentur_report.xlsx", "Report", 12, "Tarkona 41 TV")


def cell(brand, media, kw, agency, status="ok", period="2026-Q4"):
    return Cell(CellKey(period, brand, media, kw), 100.0, 100.0, agency, 90.0, status, ())


def rules():
    return [
        Rule("R01", "Woche", "Week", "Sonntag zählt vor.", "w", "mistake", "Modul1", 3, 4,
             "DatePart", "fixed"),
        Rule("R07", "Faktor", "Factor", "Woher kommt 0,62?", "w", "question", "Modul1", 9, 9,
             "* 0.62", "open"),
    ]  # fmt: skip


def result(period="2026-Q4", profile="corrected"):
    cells = (
        cell("Tarkona", "TV", 41, 100.0, "ok", period),
        cell("Tarkona", "TV", 53, None, "fehlt", period),
        cell("Tarkona", "TV", 1, 80.0, "pruefen", period),
        cell("Almedo", "Online", 41, None, "leer", period),
    )
    findings = (
        Finding("F2", "abweichung", "mittel", CellKey(period, "Tarkona", "TV", 1), 100.0, 80.0,
                -20.0, "Netto weicht um 20 % ab.", "d", (SOURCE, SHEET_SOURCE)),
        Finding("F1", "fehlt_im_report", "hoch", CellKey(period, "Tarkona", "TV", 53), 100.0, None,
                None, "=HYPERLINK(\"x\")", "m", (SOURCE,)),
    )  # fmt: skip
    matches = (
        BrandMatch(SOURCE, "Tarkonna\x07 Gold", "Tarkona", "review", 0.71, "unsicher"),
        BrandMatch(SOURCE, "Sorvelin", "Sorvelin", "dictionary", 1.0, "exact"),
        BrandMatch(SOURCE, "Brennhof Käse", "Brenhof", "llm", 0.7, "Produktwort", "Brennhof"),
        BrandMatch(SHEET_SOURCE, "Brennhof Tor", None, "llm", 0.7, "Fremd", "Brennhof Tor"),
    )
    skipped = (Skipped(SOURCE, f"KW 12 liegt nicht in {period}."),)
    rows = {"auftraege.csv": 12}
    return RunResult(period, profile, cells, findings, matches, rows, 0.5, skipped)


def reviewed(root, client):
    first, second = rules()
    return [
        ReviewedRule(first, ("K10",), "rule", "Notiz"),
        ReviewedRule(second, (), None, "Von Hand"),
    ]


class Engine:
    def __init__(self):
        self.calls = []

    def run(self, folder, profile="corrected", fixes=None, resolver=None):
        folder = Path(folder)
        if (folder / "auftraege.csv").read_bytes().startswith(b"broken"):
            raise ValueError("auftraege.csv: Spalte Netto fehlt")
        self.calls.append((folder.name, profile, fixes, resolver))
        if fixes is None:
            fixes = FIXES if profile == "corrected" else frozenset()
        agency = {41: 10.0, 42: 10.0, 43: 10.0, 44: 10.0}
        if "R01" in fixes:
            agency[41] = 20.0
            agency[43] = 30.0
        if "R03" in fixes:
            agency[43] = 40.0
        if "R08" in fixes and "R11" in fixes:
            agency[44] = 50.0
        cells = tuple(cell("Tarkona", "TV", kw, v, "ok", folder.name) for kw, v in agency.items())
        base = result(folder.name, profile)
        return RunResult(folder.name, profile, cells, base.findings, base.matches,
                         base.rows_read, 0.5, base.skipped)  # fmt: skip


class Workbook:
    def to_dict(self):
        return {
            "file": "alt.xlsm",
            "modules": [{"name": "Modul1", "lines": ["Sub A()"], "dead": False}],
            "sheets": [{"name": "tmp2", "visibility": "veryHidden"}],
            "calls": [{"from": "A", "to": "B", "line": 1}],
            "buttons": [{"sheet": "tmp2", "caption": "Start", "macro": "A"}],
        }


def evaluate(folder, resolver=None):
    row = {"method": "macro", "precision": 0.5, "recall": 0.75, "false_hits": 2, "missed": 1,
           "to_review": 0}  # fmt: skip
    return {"evaluation": [row], "examples": [{"text": "Tarkona", "source": "x"}]}


def status_quality(folder, resolver=None):
    example = {"corrected": "pruefen", "texts": [{"method": "review"}]}
    silent = {"corrected": "ok", "texts": [{"method": "fuzzy"}]}
    return {"cells": 4, "macro_wrong": 3, "corrected_wrong": 2,
            "corrected_wrong_examples": [example, silent]}  # fmt: skip


def install(monkeypatch, with_llm=True):
    engine = Engine()

    def module(name, **members):
        fake = types.ModuleType(name)
        fake.__dict__.update(members)
        monkeypatch.setitem(sys.modules, name, fake)

    class Recorded:
        def __init__(self, folder):
            self.folder = folder
            self.used = {
                name: {"model": "gpt-5.4-mini", "recorded_on": "2026-12-31",
                       "tokens_in": 10, "tokens_out": 3}
                for name in ("a", "b")
            }  # fmt: skip

    module("macro_rescue.engine", run=engine.run, compare_with_golden=lambda result, path: {
        "cells": 4, "equal": 4, "different": 0, "examples": []})  # fmt: skip
    module("macro_rescue.reader", extract=lambda xlsm: Workbook(),
           catalogue=lambda workbook, client: rules(),
           load_review=lambda path: types.SimpleNamespace(rules=()))  # fmt: skip
    module("macro_rescue.llm", RecordedClient=Recorded, AzureClient=object,
           RecordingClient=lambda client, folder: Recorded(folder))  # fmt: skip
    module("macro_rescue.report.quality", status_quality=status_quality)
    monkeypatch.setattr("macro_rescue.report.pipeline.reviewed", reviewed)
    monkeypatch.setattr("macro_rescue.report.site.workbook_view", lambda xlsm: {"tmp2": {}})
    monkeypatch.setattr("macro_rescue.report.site.button_cells", lambda xlsm: {})
    module("macro_rescue.brands.llm", make_resolver=lambda client: ("resolver", client))
    module("macro_rescue.brands.evaluate", evaluate=evaluate)
    return engine


def quarter(folder, skip=(), content=b"x"):
    folder.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        if name not in skip:
            (folder / name).write_bytes(content + name.encode())
    return folder


def project(root):
    for period in ("2026-Q3", "2026-Q4"):
        quarter(root / "data" / period)
    (root / "legacy").mkdir()
    (root / "legacy" / "Werbecontrolling_v7_final_NEU.xlsm").write_bytes(b"x")
    (root / "legacy" / "golden").mkdir()
    for period in ("2026-Q3", "2026-Q4"):
        (root / "legacy" / "golden" / f"{period}.csv").write_text("x")
    (root / "legacy" / "review.yaml").write_text("x")
    (root / "recordings").mkdir()
    return root
