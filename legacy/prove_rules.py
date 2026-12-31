"""Remove one rule at a time from the macro and count the golden cells that change."""

import csv
import re
from concurrent.futures import ThreadPoolExecutor

from legacy.build.workbook import ROOT, WEEKS, read_sources
from legacy.run_golden import execute_period, read_golden

EFFECT = ROOT / "legacy" / "rule_effect.csv"
COLUMNS = ("Regel", "Periode", "Zellen", "Status")
DATE_PART = 'DatePart("ww", ws.Cells(r, 2).Value'
BRENNHOF_LINE = r'    If FindeMarke = "" And InStr\(t, "BRENNHOF"\).*\n'
REMOVALS = {
    "R01": [("Modul1", re.escape(DATE_PART), f"{DATE_PART}, 2, 2")],
    "R02": [("Modul2", r"            Exit For\n", "")],
    "R03": [("Modul2", BRENNHOF_LINE, "")],
    "R04": [("Modul2", r"Then tol = 0\.05", "Then tol = 0.1")],
    "R05": [("Modul1", r" \* 0\.85", "")],
    "R06": [("Modul2", r"abgabe = 1\.05", "abgabe = 1")],
    "R07": [("Modul2", r" \* 0\.62", "")],
    "R08": [("Modul1", r'If ws\.Cells\(r, 7\)\.Value <> "storniert" Then', "If True Then")],
    "R09": [("Modul1", r"betrag >= 50", "betrag >= 0")],
    "R10": [("Modul2", r"        ab\.Cells\(r, 8\)\.Interior\.ColorIndex = farbe\n", "")],
    "R11": [("Modul1", r"        If IsNumeric", "        betrag = 0\n        If IsNumeric")],
    "R12": [("Modul2", r"kw < 36", "kw < 0")],
    "R13": [("Modul2", r'        If farbe = 4 Then s = "erledigt"\n', "")],
    "R14": [("Modul2", r"= Round\((.*), 0\)", r"= Int(\1 + 0.5)")],
}


def sources_without(rule: str) -> dict[str, str]:
    sources = read_sources()
    if rule == "R15":
        del sources["Modul3"]
        return sources
    for module, pattern, replacement in REMOVALS[rule]:
        changed, hits = re.subn(pattern, replacement, sources[module])
        if not hits:
            raise ValueError(f"{rule}: pattern not found in {module}")
        sources[module] = changed
    return sources


def effect(rule: str, period: str) -> dict[str, str]:
    pairs = list(
        zip(read_golden(period), execute_period(period, sources_without(rule)), strict=True)
    )
    cells = sum(before != after for before, after in pairs)
    status = sum(before["Status"] != after["Status"] for before, after in pairs)
    return dict(zip(COLUMNS, (rule, period, str(cells), str(status)), strict=True))


def prove(periods: tuple[str, ...] = tuple(WEEKS)) -> list[dict[str, str]]:
    jobs = [(rule, period) for rule in (*REMOVALS, "R15") for period in periods]
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(lambda job: effect(*job), jobs))


def read_effect() -> list[dict[str, str]]:
    with EFFECT.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def main() -> None:
    rows = prove()
    with EFFECT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, delimiter=";", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(EFFECT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
