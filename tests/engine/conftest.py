import shutil
from pathlib import Path

import openpyxl
import pytest

DATA = Path(__file__).parents[2] / "data"


class Case:
    def __init__(self, folder: Path):
        self.folder = folder

    def csv_lines(self, name: str) -> list[str]:
        return (self.folder / name).read_bytes().decode("cp1252").splitlines()

    def write_csv(self, name: str, lines: list[str]) -> None:
        (self.folder / name).write_bytes("\r\n".join([*lines, ""]).encode("cp1252"))

    def append(self, name: str, line: str) -> int:
        lines = [*self.csv_lines(name), line]
        self.write_csv(name, lines)
        return len(lines)

    def change_field(self, name: str, row: int, column: int, value: str) -> list[str]:
        lines = self.csv_lines(name)
        fields = lines[row - 1].split(";")
        before = list(fields)
        fields[column] = value
        lines[row - 1] = ";".join(fields)
        self.write_csv(name, lines)
        return before

    def set_cell(self, name: str, place: str, value: object) -> None:
        book = openpyxl.load_workbook(self.folder / name)
        book.worksheets[0][place] = value
        book.save(self.folder / name)


@pytest.fixture
def q4(tmp_path):
    return Case(Path(shutil.copytree(DATA / "2026-Q4", tmp_path / "2026-Q4")))


@pytest.fixture
def q3(tmp_path):
    return Case(Path(shutil.copytree(DATA / "2026-Q3", tmp_path / "2026-Q3")))


def cell(result, brand, media, kw):
    return next(
        c for c in result.cells if (c.key.brand, c.key.media, c.key.kw) == (brand, media, kw)
    )


@pytest.fixture
def pick():
    return cell
