import base64
import io
import json
import re
import resource
import struct
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QUARTER = ROOT / "data" / "2026-Q4"
SHEET = "xl/worksheets/sheet1.xml"
MEGABYTE = 1024 * 1024
WORKBOOKS = ("mediaplan.xlsx", "agentur_report.xlsx")
END_OF_ROWS = b"</sheetData>"


def changed(name: str, part: str, change) -> bytes:
    buffer = io.BytesIO()
    with (
        zipfile.ZipFile(QUARTER / name) as source,
        zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target,
    ):
        for entry in source.namelist():
            content = source.read(entry)
            target.writestr(entry, change(content) if entry == part else content)
    return buffer.getvalue()


def with_rows(name: str, rows: bytes) -> bytes:
    return changed(name, SHEET, lambda xml: xml.replace(END_OF_ROWS, rows + END_OF_ROWS))


def last_row(column: str) -> bytes:
    cell = f'<row r="1048576"><c r="{column}1048576"/></row>'.encode()

    def change(xml: bytes) -> bytes:
        small = re.sub(rb'<dimension ref="[^"]*"', b'<dimension ref="A1:B2"', xml)
        return small.replace(END_OF_ROWS, cell + END_OF_ROWS)

    return changed("mediaplan.xlsx", SHEET, change)


def filled(piece: bytes, megabytes: float) -> bytes:
    return piece * int(megabytes * MEGABYTE / len(piece))


def cells(megabytes: float) -> bytes:
    row = b"<row>" + b"<c><v>1</v></c>" * 40 + b"</row>"
    return with_rows("agentur_report.xlsx", filled(row, megabytes))


def one_wide_row(megabytes: float) -> bytes:
    return with_rows("agentur_report.xlsx", b"<row>" + filled(b"<c/>", megabytes) + b"</row>")


def attributes(megabytes: float) -> bytes:
    names = b" ".join(b'a%d=""' % number for number in range(int(megabytes * MEGABYTE / 11)))
    return with_rows("agentur_report.xlsx", b"<row " + names + b"/>")


def shared_strings(megabytes: float) -> bytes:
    return changed(
        "agentur_report.xlsx",
        "xl/sharedStrings.xml",
        lambda xml: xml.replace(b"</sst>", filled(b"<si/>", megabytes) + b"</sst>"),
    )


def false_size(megabytes: float) -> bytes:
    content = bytearray(cells(megabytes))
    start = content.index(b"PK\x01\x02")
    while content[start + 46 : start + 46 + len(SHEET)] != SHEET.encode():
        start = content.index(b"PK\x01\x02", start + 4)
    content[start + 24 : start + 28] = struct.pack("<I", 1000)
    return bytes(content)


def directory(entries: int) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        book.writestr("xl/workbook.xml", "")
        entry = book.infolist()[0]
        book.filelist.extend([entry] * entries)
    return buffer.getvalue()


def entities() -> bytes:
    levels = b"".join(
        b'<!ENTITY e%d "%s">' % (level, b"&e%d;" % (level - 1) * 10) for level in range(1, 8)
    )
    head = b'<!DOCTYPE x [<!ENTITY e0 "' + b"x" * 100 + b'">' + levels + b"]>"
    return changed(
        "mediaplan.xlsx",
        "xl/sharedStrings.xml",
        lambda xml: head + xml.replace(b"</sst>", b"<si><t>&e7;</t></si></sst>"),
    )


def csv_file(line: bytes, megabytes: float) -> bytes:
    return (QUARTER / "auftraege.csv").read_bytes() + filled(line, megabytes)


def full_csv() -> bytes:
    lines = (QUARTER / "werbetracking.csv").read_bytes().splitlines(keepends=True)
    return lines[0] + b"".join(lines[1:] * 20)[: 19_000 * 80]


def styles(formats: bytes, cells: int = 1) -> bytes:
    start = b'<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    used = b'<cellXfs><xf numFmtId="170"/>' + b'<xf numFmtId="170"/>' * cells + b"</cellXfs>"
    xml = start + b"<numFmts>" + formats + b"</numFmts>" + used + b"</styleSheet>"
    return changed("mediaplan.xlsx", "xl/styles.xml", lambda _: xml)


def number_format(length: int, cells: int = 1) -> bytes:
    return styles(b'<numFmt numFmtId="170" formatCode="' + b"[" * length + b'"/>', cells)


def print_area(name: bytes, megabytes: float) -> bytes:
    start = b'<definedNames><definedName name="_xlnm.' + name + b'" localSheetId="0">'
    names = start + filled(b"$A$1:", megabytes) + b"</definedName></definedNames>"
    return changed(
        "mediaplan.xlsx",
        "xl/workbook.xml",
        lambda xml: xml.replace(b"</sheets>", b"</sheets>" + names),
    )


def long_range(before: bytes, after: bytes) -> bytes:
    end = END_OF_ROWS + before + filled(b"A1 ", 10) + after
    return changed("mediaplan.xlsx", SHEET, lambda xml: xml.replace(END_OF_ROWS, end))


def many_sheets(count: int) -> bytes:
    def change(xml: bytes) -> bytes:
        sheet = re.search(rb"<sheet [^>]*/>", xml)[0]
        return xml.replace(sheet, sheet * count)

    return changed("mediaplan.xlsx", "xl/workbook.xml", change)


def long_cell(megabytes: float) -> bytes:
    text = b'<row><c t="inlineStr"><is><t>' + filled(b"a b ", megabytes) + b"</t></is></c></row>"
    return with_rows("agentur_report.xlsx", text)


def shared_text(length: int, uses: int) -> bytes:
    rows = b"".join(b"<row>" + b'<c t="s"><v>0</v></c>' * 9 + b"</row>" for _ in range(uses // 9))
    book = io.BytesIO(with_rows("agentur_report.xlsx", rows))
    long = b"<si><t>" + b"a " * (length // 2) + b"</t></si>"
    buffer = io.BytesIO()
    with (
        zipfile.ZipFile(book) as source,
        zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target,
    ):
        for entry in source.namelist():
            content = source.read(entry)
            if entry == "xl/sharedStrings.xml":
                content = re.sub(rb"<si>.*?</si>", long, content, count=1)
            target.writestr(entry, content)
    return buffer.getvalue()


def spots(length: int) -> bytes:
    head = (QUARTER / "werbetracking.csv").read_bytes().splitlines(keepends=True)[0]
    words = [f"{number * 7919 % 9999991:x}wort" for number in range(18_000 * 8)]
    lines = []
    for number in range(18_000):
        text = " ".join(words[number * 8 : number * 8 + 8] * 12)[:length]
        lines.append(f"T{number};05.10.2026;TV;Ost;{text};900,00\r\n".encode())
    return head + b"".join(lines)


UNUSED = {
    "print area": lambda: {"mediaplan.xlsx": print_area(b"Print_Area", 15)},
    "print titles": lambda: {"mediaplan.xlsx": print_area(b"Print_Titles", 15)},
    "formatting range": lambda: {
        "mediaplan.xlsx": long_range(
            b'<conditionalFormatting sqref="',
            b'"><cfRule type="expression" priority="1"/></conditionalFormatting>',
        )
    },
    "validation range": lambda: {
        "mediaplan.xlsx": long_range(
            b'<dataValidations><dataValidation sqref="', b'"/></dataValidations>'
        )
    },
}
AT_THE_LIMIT = {
    "number formats": lambda: {"mediaplan.xlsx": number_format(255, 50_000)},
    "spots": lambda: {"werbetracking.csv": spots(60)},
    "cells": lambda: {name: with_rows(name, dense_rows()) for name in WORKBOOKS},
    "strings": lambda: {"agentur_report.xlsx": shared_strings(2.3)},
    "attributes": lambda: {"agentur_report.xlsx": attributes(4.9)},
    "text": lambda: {"agentur_report.xlsx": with_rows("agentur_report.xlsx", b" " * 19 * MEGABYTE)},
    "csv rows": lambda: {"werbetracking.csv": full_csv()},
    "csv fields": lambda: {"auftraege.csv": wide_csv()},
}
CASES = {
    "number format": lambda: {"mediaplan.xlsx": number_format(300_000)},
    "long number format": lambda: {"mediaplan.xlsx": number_format(19 * MEGABYTE)},
    "many sheets": lambda: {"mediaplan.xlsx": many_sheets(50_000)},
    "long cell": lambda: {"agentur_report.xlsx": long_cell(18)},
    "shared long text": lambda: {"agentur_report.xlsx": shared_text(40_000, 9)},
    "shared text in many cells": lambda: {"agentur_report.xlsx": shared_text(32_000, 60_000)},
    "long spots": lambda: {"werbetracking.csv": spots(700)},
    "last row": lambda: {"mediaplan.xlsx": last_row("A")},
    "last cell": lambda: {"mediaplan.xlsx": last_row("XFD")},
    "60 MB of cells": lambda: {"agentur_report.xlsx": cells(60)},
    "cells below the size limit": lambda: {"agentur_report.xlsx": cells(19)},
    "cells below all size limits": lambda: {"agentur_report.xlsx": cells(2.5)},
    "one wide row": lambda: {"agentur_report.xlsx": one_wide_row(19)},
    "attributes": lambda: {"agentur_report.xlsx": attributes(19)},
    "shared strings": lambda: {"agentur_report.xlsx": shared_strings(19)},
    "false size": lambda: {"agentur_report.xlsx": false_size(200)},
    "many entries": lambda: {"mediaplan.xlsx": directory(200_000)},
    "entities": lambda: {"mediaplan.xlsx": entities()},
    "csv rows": lambda: {"auftraege.csv": csv_file(b"\n", 14)},
    "csv columns": lambda: {"auftraege.csv": csv_file(b"ab;", 14)},
    "csv text": lambda: {"auftraege.csv": csv_file(b"a;b;c\n", 14)},
    "sum of files": lambda: {
        "mediaplan.xlsx": with_rows("mediaplan.xlsx", b" " * 11 * MEGABYTE),
        "agentur_report.xlsx": with_rows("agentur_report.xlsx", b" " * 11 * MEGABYTE),
    },
}


def dense_rows() -> bytes:
    return b"".join(
        b'<row r="%d">' % number + b"<c/>" * 99 + b"</row>" for number in range(300, 5000)
    )


def wide_csv() -> bytes:
    head, line = (QUARTER / "auftraege.csv").read_bytes().split(b"\r\n")[:2]
    return head + b"\r\n" + (line + b";" * 98 + b"\r\n") * 18_000


def request(contents: dict[str, bytes]) -> bytes:
    files = {
        path.name: path.read_bytes()
        for path in sorted(QUARTER.iterdir())
        if path.name != "truth.csv"
    }
    items = [
        {"name": name, "content_base64": base64.b64encode(content).decode()}
        for name, content in {**files, **contents}.items()
    ]
    return json.dumps({"period": QUARTER.name, "files": items}).encode()


def peak_megabytes() -> float:
    if sys.platform == "linux":
        status = Path("/proc/self/status").read_text(encoding="ascii")
        return int(re.search(r"VmHWM:\s*(\d+) kB", status)[1]) / 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / MEGABYTE


def main() -> None:
    sys.path.insert(0, str(ROOT / "microsoft" / "function"))
    import service

    from macro_rescue.engine import run
    from macro_rescue.report.excel import write

    raw = Path(sys.argv[1]).read_bytes()
    started = time.perf_counter()
    reply = service.reconcile(raw, lambda: service.Tools(run, write, []))
    answer = {
        "status": int(reply.status),
        "error": reply.body.get("error"),
        "seconds": time.perf_counter() - started,
        "megabytes": peak_megabytes(),
    }
    print(json.dumps(answer))


if __name__ == "__main__":
    main()
