import html
import posixpath
import re
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from oletools.olevba import VBA_Parser
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .workbook import Button, Module, Sheet, Workbook

SHEET_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
SHAPE = re.compile(r"<v:shape\b.*?</v:shape>", re.DOTALL | re.IGNORECASE)
SHAPE_MACRO = re.compile(r"<x:FmlaMacro>(.*?)</x:FmlaMacro>", re.DOTALL | re.IGNORECASE)
SHAPE_TEXT = re.compile(r"<v:textbox\b[^>]*>(.*?)</v:textbox>", re.DOTALL | re.IGNORECASE)
MACRO_ATTRIBUTE = re.compile(r'\bmacro="([^"]+)"')
FORMULA_FUNCTION = re.compile(r"(?<![\w.])([^\W\d]\w*)\(")


class ReaderError(ValueError):
    """The workbook cannot be read."""


def _relations(archive: ZipFile, part: str) -> dict[str, str]:
    folder, name = posixpath.split(part)
    path = f"{folder}/_rels/{name}.rels"
    if path not in archive.namelist():
        return {}
    return {
        item.get("Id"): posixpath.normpath(posixpath.join(folder, item.get("Target"))).lstrip("/")
        if not item.get("Target").startswith("/")
        else item.get("Target").lstrip("/")
        for item in ElementTree.fromstring(archive.read(path))
        if item.get("TargetMode") != "External"
    }


def _plain(markup: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def _buttons(archive: ZipFile, sheet: str, part: str) -> list[Button]:
    captions: dict[str, str] = {}
    markup = archive.read(part).decode("utf-8", "replace")
    parts = [p for p in _relations(archive, part).values() if p in archive.namelist()]
    for path in parts:
        if path.endswith(".vml"):
            for shape in SHAPE.findall(archive.read(path).decode("utf-8", "replace")):
                macro = SHAPE_MACRO.search(shape)
                if macro:
                    text = SHAPE_TEXT.search(shape)
                    captions[html.unescape(macro[1])] = _plain(text[1]) if text else ""
        elif "/drawings/" in path:
            drawing = archive.read(path).decode("utf-8", "replace")
            for block in re.findall(r"<xdr:sp\b.*?</xdr:sp>", drawing, re.DOTALL):
                macro = MACRO_ATTRIBUTE.search(block)
                if macro:
                    text = " ".join(re.findall(r"<a:t>(.*?)</a:t>", block, re.DOTALL))
                    captions.setdefault(html.unescape(macro[1]), _plain(text))
    for macro in MACRO_ATTRIBUTE.findall(markup):
        captions.setdefault(html.unescape(macro), "")
    return [Button(sheet, text, macro.rsplit("!", 1)[-1]) for macro, text in captions.items()]


def _sheets(archive: ZipFile) -> tuple[list[Sheet], list[Button], set[str]]:
    book = ElementTree.fromstring(archive.read("xl/workbook.xml"))
    relations = _relations(archive, "xl/workbook.xml")
    sheets, buttons, functions = [], [], set()
    for item in book.iter(f"{SHEET_NS}sheet"):
        name, part = item.get("name"), relations[item.get(REL_ID)]
        root = ElementTree.fromstring(archive.read(part))
        properties = root.find(f"{SHEET_NS}sheetPr")
        code_name = "" if properties is None else properties.get("codeName", "")
        sheets.append(Sheet(name, item.get("state", "visible"), code_name))
        buttons += _buttons(archive, name, part)
        for formula in root.iter(f"{SHEET_NS}f"):
            functions |= {n.lower() for n in FORMULA_FUNCTION.findall(formula.text or "")}
    return sheets, buttons, functions


def _header(rows: list[tuple]) -> tuple[tuple[str, str], ...]:
    for row, below in pairwise([*rows, ()]):
        texts = [(get_column_letter(n), v) for n, v in enumerate(row, 1) if isinstance(v, str)]
        if len(texts) < 2:
            continue
        others = [value for value in below if value is not None]
        is_list = others and all(isinstance(value, str) for value in others)
        return () if is_list else tuple((letter, " ".join(v.split())) for letter, v in texts)
    return ()


def _with_headers(xlsm: Path, sheets: list[Sheet]) -> list[Sheet]:
    book = load_workbook(xlsm, read_only=True, data_only=True)
    try:
        return [
            replace(s, headers=_header(list(book[s.name].iter_rows(max_row=10, values_only=True))))
            for s in sheets
        ]
    finally:
        book.close()


def _kind(file_name: str, code: str) -> str:
    if file_name.endswith(".frm"):
        return "form"
    if re.search(r'^Attribute VB_Base = "0\{000208', code, re.MULTILINE):
        return "document"
    return "class" if file_name.endswith(".cls") else "standard"


def _modules(xlsm: Path) -> list[Module]:
    parser = VBA_Parser(str(xlsm))
    try:
        modules = []
        for _, _, file_name, code in parser.extract_macros():
            lines = tuple(code.replace("\r\n", "\n").rstrip("\n").split("\n"))
            has_code = any(line.strip() and not line.startswith("Attribute ") for line in lines)
            if has_code:
                name = re.search(r'^Attribute VB_Name = "(.+)"', code, re.MULTILINE)
                stem = name[1] if name else Path(file_name).stem
                modules.append(Module(stem, lines, _kind(file_name, code)))
        return modules
    finally:
        parser.close()


def extract(xlsm: Path) -> Workbook:
    xlsm = Path(xlsm)
    if not xlsm.is_file():
        raise ReaderError(f"{xlsm.name}: Datei nicht gefunden")
    try:
        with ZipFile(xlsm) as archive:
            has_macros = "xl/vbaProject.bin" in archive.namelist()
            sheets, buttons, functions = _sheets(archive)
    except (BadZipFile, KeyError, ElementTree.ParseError) as error:
        raise ReaderError(f"{xlsm.name}: keine lesbare Excel-Datei (.xlsm)") from error
    if not has_macros:
        raise ReaderError(f"{xlsm.name}: enthält keine Makros")
    sheets = _with_headers(xlsm, sheets)
    return Workbook(
        xlsm.name, tuple(_modules(xlsm)), tuple(sheets), tuple(buttons), frozenset(functions)
    )
