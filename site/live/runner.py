import json
import shutil
from dataclasses import fields
from pathlib import Path

from openpyxl import load_workbook

from macro_rescue.contracts import Rule
from macro_rescue.engine import run
from macro_rescue.report.excel import write

REPORT = "agentur_report.xlsx"


def change_amount(folder: str, target: str, row: int, amount: float | str) -> str:
    changed = Path(target) / Path(folder).name
    shutil.rmtree(changed, ignore_errors=True)
    shutil.copytree(folder, changed)
    workbook = load_workbook(changed / REPORT)
    sheet = workbook["Report"]
    header = [cell.value for cell in sheet[1]]
    sheet.cell(row=row, column=header.index("Netto") + 1, value=amount)
    workbook.save(changed / REPORT)
    return str(changed)


def check(folder: str):
    return run(Path(folder), profile="corrected")


def report(result, rules: list[dict], path: str) -> str:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    names = [field.name for field in fields(Rule)]
    write(result, [Rule(**{name: rule[name] for name in names}) for rule in rules], target)
    return path


def as_json(result) -> str:
    return json.dumps(result.to_dict(), ensure_ascii=False)
