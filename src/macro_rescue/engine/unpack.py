import io
import zipfile

from ..errors import InputError

MAX_BYTES = 20 * 1024 * 1024
MAX_MARKS = 500_000
MAX_PARTS = 1000
CHUNK = 64 * 1024
MAX_ROWS = 20_000
MAX_COLUMNS = 100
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
    """Unpack every part once within the limits, so that the reader cannot expand it further."""
    target = io.BytesIO()
    marks = 0
    with _open(name, content) as source, zipfile.ZipFile(target, "w") as plain:
        for part in {entry.filename: entry for entry in source.infolist()}.values():
            data = _read(name, source, part)
            marks += data.count(b"<") + data.count(b"=")
            if marks > MAX_MARKS:
                raise InputError(f"{name}: Die Datei enthält zu viele Zellen oder Formate.")
            if b"<!DOCTYPE" in data.replace(b"\0", b""):
                raise _unreadable(name)
            plain.writestr(part.filename, data)
    return target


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


def _read(name: str, source: zipfile.ZipFile, part: zipfile.ZipInfo) -> bytes:
    try:
        with source.open(part) as handle:
            return b"".join(iter(lambda: handle.read(CHUNK), b""))
    except Exception:
        raise _unreadable(name) from None


def _unreadable(name: str) -> InputError:
    return InputError(f"{name}: Die Datei ist keine lesbare Excel-Datei.")
