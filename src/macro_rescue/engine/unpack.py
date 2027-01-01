import html
import io
import re
import zipfile
from collections.abc import Callable
from xml.parsers.expat import ParserCreate

from openpyxl.packaging.manifest import Manifest
from openpyxl.packaging.relationship import get_dependents, get_rels_path
from openpyxl.reader.excel import _find_workbook_part
from openpyxl.xml.constants import ARC_CONTENT_TYPES, ARC_STYLE, SHARED_STRINGS
from openpyxl.xml.functions import fromstring

from ..errors import InputError

MAX_BYTES = 20 * 1024 * 1024
MAX_MARKS = 500_000
MAX_PARTS = 1000
CHUNK = 64 * 1024
MAX_ROWS = 20_000
MAX_COLUMNS = 100
MAX_SHEETS = 200
MAX_FORMAT = 255
MAX_TEXT = 32_767
WIDE = (b"\xff\xfe", b"\xfe\xff", b"<\0", b"\0<")
ENCODING = re.compile(rb"""^<\?xml[^>]*?encoding\s*=\s*["']([^"']*)""")
ENCODINGS = {b"utf-8", b"us-ascii", b"iso-8859-1", b"windows-1252"}
FORMAT = re.compile(rb"""formatCode\s*=\s*("[^"]*"|'[^']*')""")
TAG = re.compile(rb"""<(?:[^>"']++|"[^"]*+"|'[^']*+')*+>""")
METHODS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
TOO_BIG = "Der Inhalt der Dateien ist zu groß. Erlaubt sind entpackt zusammen 20 MB."


def check_size(contents: dict[str, bytes]) -> None:
    if sum(_size(name, content) for name, content in contents.items()) > MAX_BYTES:
        raise InputError(TOO_BIG)


def check_place(place: str, row: int, column: int) -> None:
    if row > MAX_ROWS:
        raise InputError(
            f"{place}: Es gibt Zellen nach Zeile {MAX_ROWS}. "
            "Bitte überflüssige Zeilen löschen, auch leere mit Format."
        )
    if column > MAX_COLUMNS:
        raise InputError(
            f"{place}: Es gibt Zellen nach Spalte {MAX_COLUMNS}. "
            "Bitte überflüssige Spalten löschen, auch leere mit Format."
        )


def plain_workbook(name: str, content: bytes) -> io.BytesIO:
    """Copy only the parts the reader needs, unpacked once and within the limits."""
    target = io.BytesIO()
    marks = 0
    with _open(name, content) as source, zipfile.ZipFile(target, "w") as plain:

        def copy(part: str, clean: Callable[[bytes], bytes] = bytes) -> None:
            nonlocal marks
            if part in plain.namelist():
                return
            data = _read(name, source, part)
            marks += data.count(b"<") + data.count(b"=")
            if marks > MAX_MARKS:
                raise InputError(f"{name}: Die Datei enthält zu viele Zellen oder Formate.")
            if _is_odd(data):
                raise _unreadable(name)
            _check_formats(name, data)
            plain.writestr(part, clean(data))

        try:
            _copy_needed(plain, set(source.namelist()), copy)
        except InputError:
            raise
        except Exception:
            raise _unreadable(name) from None
    return target


def _copy_needed(plain: zipfile.ZipFile, present: set[str], copy: Callable[..., None]) -> None:
    copy(ARC_CONTENT_TYPES)
    package = Manifest.from_tree(fromstring(plain.read(ARC_CONTENT_TYPES)))
    workbook = _find_workbook_part(package).PartName[1:]
    if workbook in plain.namelist():
        raise ValueError(workbook)
    links = get_rels_path(workbook)
    copy(workbook, _without_names)
    copy(links)
    strings = package.find(SHARED_STRINGS)
    if strings is not None:
        copy(strings.PartName[1:])
    if ARC_STYLE in present:
        copy(ARC_STYLE)
    for link in get_dependents(plain, links):
        if link.Type.endswith("/worksheet") and link.target in present:
            copy(link.target)


def _is_odd(data: bytes) -> bool:
    declared = ENCODING.match(data[:1000].removeprefix(b"\xef\xbb\xbf"))
    return (
        data.startswith(WIDE)
        or b"<!DOCTYPE" in data
        or (declared is not None and declared[1].lower() not in ENCODINGS)
        or data.count(b"sheetId") > MAX_SHEETS
    )


def _check_formats(name: str, data: bytes) -> None:
    for found in FORMAT.finditer(data):
        if len(html.unescape(found[1][1:-1].decode("utf-8", "replace"))) > MAX_FORMAT:
            raise InputError(f"{name}: Ein Zahlenformat hat mehr als {MAX_FORMAT} Zeichen.")


def _without_names(data: bytes) -> bytes:
    spans = _name_spans(data)
    starts = [0, *(end for _, end in spans)]
    ends = [*(start for start, _ in spans), len(data)]
    return b"".join(data[start:end] for start, end in zip(starts, ends, strict=True))


def _name_spans(data: bytes) -> list[tuple[int, int]]:
    """Find the elements with the parser of the reader, so both see the same ones."""
    parser = ParserCreate()
    spans: list[tuple[int, int]] = []
    open_tags: list[int] = []

    def opened(tag: str, _: dict[str, str]) -> None:
        open_tags.append(parser.CurrentByteIndex)

    def closed(tag: str) -> None:
        start = open_tags.pop()
        if len(open_tags) != 1 or tag.rpartition(":")[2] != "definedNames":
            return
        end = TAG.match(data, start).end()
        if data[end - 2 : end] != b"/>":
            end = data.index(b">", parser.CurrentByteIndex) + 1
        spans.append((start, end))

    parser.StartElementHandler = opened
    parser.EndElementHandler = closed
    parser.Parse(data, True)
    return spans


def _size(name: str, content: bytes) -> int:
    if not name.endswith(".xlsx"):
        return len(content)
    with _open(name, content) as book:
        return sum(entry.file_size for entry in book.infolist())


def _open(name: str, content: bytes) -> zipfile.ZipFile:
    if content.count(b"PK\x01\x02") > MAX_PARTS:
        raise _unreadable(name)
    try:
        book = zipfile.ZipFile(io.BytesIO(content))
    except Exception:
        raise _unreadable(name) from None
    if any(entry.compress_type not in METHODS for entry in book.infolist()):
        raise _unreadable(name)
    return book


def _read(name: str, source: zipfile.ZipFile, part: str) -> bytes:
    try:
        with source.open(part) as handle:
            return b"".join(iter(lambda: handle.read(CHUNK), b""))
    except Exception:
        raise _unreadable(name) from None


def _unreadable(name: str) -> InputError:
    return InputError(f"{name}: Die Datei ist keine lesbare Excel-Datei.")
