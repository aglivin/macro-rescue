import csv
import time
from pathlib import Path

from openpyxl import load_workbook

from macro_rescue.contracts import Cell, CellKey, Finding, RunResult, SourceRef


def _orders(path: Path) -> dict:
    with path.open(encoding="cp1252", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    return {
        (row["Marke"], row["Mediengattung"], int(row["KW"])): (
            line,
            float(row["Netto"].replace(".", "").replace(",", ".")),
            ";".join(row.values()),
        )
        for line, row in enumerate(rows, start=2)
    }


def run(folder, profile="corrected", fixes=None, resolver=None) -> RunResult:
    start = time.perf_counter()
    folder = Path(folder)
    orders = _orders(folder / "auftraege.csv")
    sheet = load_workbook(folder / "agentur_report.xlsx")["Report"]
    cells = []
    findings = []
    for number, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        brand, kw, media, _, net = row[:5]
        line, expected, text = orders[(brand, media, kw)]
        key = CellKey(folder.name, brand, media, kw)
        actual = net if isinstance(net, int | float) else None
        deviation = None if actual is None else round((actual - expected) / expected * 100, 1)
        limit = 5 if media in {"TV", "Hörfunk"} else 10
        status = "ok" if deviation is not None and abs(deviation) <= limit else "pruefen"
        cells.append(Cell(key, expected, expected, actual, None, status, ("R04",)))
        if status == "ok":
            continue
        kind = "betrag_unlesbar" if actual is None else "abweichung"
        findings.append(
            Finding(
                f"F{len(findings) + 1:03d}",
                kind,
                "mittel",
                key,
                expected,
                actual,
                deviation,
                "Der Agenturbericht weicht vom Auftrag ab.",
                "The agency report deviates from the order.",
                (
                    SourceRef("agentur_report.xlsx", "Report", number, f"{brand} | {kw} | {net}"),
                    SourceRef("auftraege.csv", None, line, text),
                ),
            )
        )
    rows_read = {"agentur_report.xlsx": len(cells), "auftraege.csv": len(orders)}
    seconds = time.perf_counter() - start
    return RunResult(folder.name, profile, tuple(cells), tuple(findings), (), rows_read, seconds)
