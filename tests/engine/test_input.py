import io
import re
import zipfile
from pathlib import Path

import openpyxl
import pytest
from openpyxl.chart import BarChart, Reference
from openpyxl.comments import Comment
from openpyxl.workbook.defined_name import DefinedName

from macro_rescue import InputError
from macro_rescue.engine import compare_with_golden, run
from macro_rescue.engine.load import load
from macro_rescue.engine.unpack import plain_workbook

GOLDEN = Path(__file__).parents[2] / "legacy" / "golden" / "2026-Q4.csv"
COLUMNS = {
    "mediaplan.xlsx": "Brutto",
    "agentur_report.xlsx": "Werbeabgabe",
    "auftraege.csv": "Netto",
    "werbetracking.csv": "Sujettext",
    "online_sujets.csv": "Anzeigentext",
}


def message(folder) -> str:
    with pytest.raises(InputError) as error:
        run(folder)
    text = str(error.value)
    assert not re.search(r"[\\/\n]", text)
    return text


def rename_column(case, name: str, column: str) -> None:
    path = case.folder / name
    if name.endswith(".csv"):
        encoded = path.read_bytes()
        path.write_bytes(encoded.replace(column.encode(), b"Neu", 1))
        return
    book = openpyxl.load_workbook(path)
    for row in book.worksheets[0].iter_rows(max_row=4):
        for cell in row:
            if cell.value == column:
                cell.value = "Neu"
    book.save(path)


@pytest.mark.parametrize("name", COLUMNS)
def test_missing_file_is_named(q4, name):
    (q4.folder / name).unlink()
    assert message(q4.folder) == f"Es fehlen Dateien: {name}."


@pytest.mark.parametrize(("name", "column"), COLUMNS.items())
def test_renamed_column_is_named(q4, name, column):
    rename_column(q4, name, column)
    text = message(q4.folder)
    assert name in text
    assert f"„{column}“ fehlt" in text


@pytest.mark.parametrize("name", ["mediaplan.xlsx", "agentur_report.xlsx"])
def test_broken_workbook_is_named(q4, name):
    (q4.folder / name).write_bytes(b"no workbook")
    assert message(q4.folder) == f"{name}: Die Datei ist keine lesbare Excel-Datei."


@pytest.mark.parametrize("name", ["mediaplan.xlsx", "agentur_report.xlsx"])
@pytest.mark.parametrize("part", ["xl/worksheets/sheet1.xml", "xl/styles.xml", "xl/workbook.xml"])
@pytest.mark.parametrize("content", [b"<a><b></a>", b""])
def test_damaged_xml_in_a_workbook_is_named(q4, name, part, content):
    path = q4.folder / name
    with zipfile.ZipFile(path) as archive:
        parts = {entry: archive.read(entry) for entry in archive.namelist()}
    assert part in parts
    with zipfile.ZipFile(path, "w") as archive:
        for entry, original in parts.items():
            archive.writestr(entry, content if entry == part else original)
    assert message(q4.folder) == f"{name}: Die Datei ist keine lesbare Excel-Datei."


def test_missing_sheet_is_named(q4):
    path = q4.folder / "agentur_report.xlsx"
    book = openpyxl.load_workbook(path)
    book["Report"].title = "Tabelle1"
    book.save(path)
    assert message(q4.folder) == "agentur_report.xlsx: Das Blatt „Report“ fehlt."


def test_file_without_rows_is_named(q4):
    q4.write_csv("werbetracking.csv", q4.csv_lines("werbetracking.csv")[:1])
    assert message(q4.folder) == "werbetracking.csv: Die Datei enthält keine Datenzeilen."


def test_wrong_quarter_is_named(q4):
    text = message(q4.folder.rename(q4.folder.parent / "2026-Q3"))
    assert "2026-Q4" in text and "2026-Q3" in text


def test_quarter_comes_from_the_title_when_the_folder_has_another_name(q4):
    folder = q4.folder.rename(q4.folder.parent / "inbox")
    assert run(folder).period == "2026-Q4"


@pytest.mark.parametrize(
    ("column", "value", "reason"),
    [
        (2, "Tarkone", "Marke „Tarkone“ ist nicht bekannt."),
        (3, "Radio", "Mediengattung „Radio“ ist nicht bekannt."),
        (4, "12", "KW 12 liegt nicht in 2026-Q4."),
        (4, "bald", "„bald“ ist keine Kalenderwoche."),
    ],
)
def test_order_that_fits_no_cell_is_kept_aside(q4, column, value, reason):
    q4.change_field("auftraege.csv", 5, column, value)
    [skipped] = run(q4.folder).skipped
    assert (skipped.source.file, skipped.source.row, skipped.reason) == ("auftraege.csv", 5, reason)
    assert run(q4.folder, profile="legacy").skipped == ()


def test_extra_separator_does_not_shift_columns(q4):
    q4.append("werbetracking.csv", "T-X;05.10.2026;Kino;Ost;Sorvelin; Shampoo;900,00")
    assert message(q4.folder).endswith("Die Zeile hat zu viele Spalten.")


@pytest.mark.parametrize("profile", ["legacy", "corrected"])
def test_bad_date_does_not_stop_the_run(q4, profile):
    q4.change_field("werbetracking.csv", 3, 1, "gestern")
    result = run(q4.folder, profile=profile)
    assert len(result.cells) == 672
    expected = [("werbetracking.csv", 3, "„gestern“ ist kein Datum.")]
    found = [(s.source.file, s.source.row, s.reason) for s in result.skipped]
    assert found == (expected if profile == "corrected" else [])


def test_delivered_quarters_have_no_skipped_rows(q3, q4):
    assert run(q3.folder).skipped == run(q4.folder).skipped == ()


def test_media_plan_of_the_whole_year_works(q3, q4):
    expected = run(q4.folder)
    old = openpyxl.load_workbook(q3.folder / "mediaplan.xlsx").worksheets[0]
    earlier = [row for row in old.iter_rows(min_row=5, values_only=True) if row[4] and row[4] < 40]
    book = openpyxl.load_workbook(q4.folder / "mediaplan.xlsx")
    sheet = book.worksheets[0]
    for row in earlier:
        sheet.append(row)
    for title in sheet.iter_rows(max_row=3):
        for cell in title:
            if cell.value and "2026-Q4" in str(cell.value):
                cell.value = "Jahr 2026"
    book.save(q4.folder / "mediaplan.xlsx")
    result = run(q4.folder)
    assert (result.cells, result.findings) == (expected.cells, expected.findings)
    assert len(result.skipped) == len(earlier) > 150
    assert {s.source.file for s in result.skipped} == {"mediaplan.xlsx"}
    assert result.skipped[0].reason == "KW 27 liegt nicht in 2026-Q4."
    legacy = run(q4.folder, profile="legacy")
    assert compare_with_golden(legacy, GOLDEN)["different"] == 0


def test_spaces_and_case_in_names_do_not_matter(q4):
    expected = run(q4.folder).cells
    fields = q4.csv_lines("auftraege.csv")[4].split(";")
    q4.change_field("auftraege.csv", 5, 2, f"\u00a0{fields[2].upper()} ")
    assert run(q4.folder).cells == expected


def test_utf8_export_gives_the_same_result(q4):
    expected = run(q4.folder)
    for name in ("auftraege.csv", "werbetracking.csv"):
        path = q4.folder / name
        path.write_bytes(path.read_bytes().decode("cp1252").encode("utf-8-sig"))
    result = run(q4.folder)
    assert (result.cells, result.findings) == (expected.cells, expected.findings)


def test_unknown_profile_and_fix_are_rejected(q4):
    with pytest.raises(ValueError, match="Profil"):
        run(q4.folder, profile="new")
    with pytest.raises(ValueError, match="R99"):
        run(q4.folder, fixes=frozenset({"R99"}))


@pytest.mark.parametrize(("discount", "keep"), [(1.2, -0.2), (-0.1, 1.1)])
def test_discount_outside_the_range_counts_like_in_the_macro(q4, pick, discount, keep):
    q4.set_cell("mediaplan.xlsx", "H5", discount)
    sheet = openpyxl.load_workbook(q4.folder / "mediaplan.xlsx").worksheets[0]
    _, brand, media, _, kw, _, gross, *_ = [cell.value for cell in sheet[5]]
    levy = 1 if media == "Online" else 1.05
    legacy = run(q4.folder, profile="legacy")
    net = gross * keep * 0.85
    expected = round(net * levy) if net > 0 else net
    assert pick(legacy, brand, media, kw).plan == pytest.approx(expected)
    assert not any(f.sources[0].row == 5 and f.type == "betrag_unlesbar" for f in legacy.findings)
    strict = run(q4.folder)
    assert pick(strict, brand, media, kw).plan is None
    assert [
        f.sources[0].row
        for f in strict.findings
        if f.type == "betrag_unlesbar" and f.sources[0].file == "mediaplan.xlsx"
    ] == [5]


def test_online_row_in_the_tracking_file_adds_no_euros_to_the_count(q4, pick):
    before = run(q4.folder)
    old = run(q4.folder, profile="legacy")
    row = q4.append("werbetracking.csv", "T-X;15.12.2026;Online;Suchnetz;Sorvelin Shampoo;9000,00")
    result = run(q4.folder)
    assert result.cells == before.cells
    [skipped] = result.skipped
    assert (skipped.source.file, skipped.source.row) == ("werbetracking.csv", row)
    assert skipped.reason == (
        "Online wird nach Sujets gezählt, nicht nach Euro. "
        "Der Betrag im Werbetracking ist nicht mitgezählt."
    )
    legacy = run(q4.folder, profile="legacy")
    key = "Sorvelin", "Online", 51
    assert pick(legacy, *key).tracking == (pick(old, *key).tracking or 0) + 9000
    assert legacy.skipped == ()


def change_sheet(path: Path, change) -> None:
    with zipfile.ZipFile(path) as archive:
        parts = {entry: archive.read(entry) for entry in archive.namelist()}
    parts["xl/worksheets/sheet1.xml"] = change(parts["xl/worksheets/sheet1.xml"])
    with zipfile.ZipFile(path, "w") as archive:
        for entry, content in parts.items():
            archive.writestr(entry, content)


@pytest.mark.parametrize(
    ("place", "part"), [("A20001", "nach Zeile 20000"), ("CW5", "nach Spalte 100")]
)
def test_cell_far_outside_is_named(q4, place, part):
    q4.set_cell("mediaplan.xlsx", place, " ")
    text = message(q4.folder)
    assert text.startswith("mediaplan.xlsx, Blatt „Mediaplan“: ")
    assert part in text


def test_csv_with_too_many_rows_is_named(q4):
    q4.write_csv("online_sujets.csv", q4.csv_lines("online_sujets.csv") + [""] * 20_000)
    assert message(q4.folder) == "online_sujets.csv: Die Datei hat mehr als 20000 Zeilen."


def test_csv_with_too_many_fields_is_named(q4):
    q4.append("auftraege.csv", ";" * 2_000_001)
    assert message(q4.folder) == "auftraege.csv: Die Datei enthält zu viele Felder."


def test_files_above_the_size_limit_are_rejected(q4):
    q4.append("auftraege.csv", " " * 21 * 1024 * 1024)
    assert "zusammen 20 MB" in message(q4.folder)


def test_wrong_dimension_and_mixed_row_order_lose_no_row(q4):
    expected = run(q4.folder)

    def shuffle(xml: bytes) -> bytes:
        rows = re.findall(rb"<row .*?</row>", xml)
        start, end = xml.index(rows[0]), xml.index(b"</sheetData>")
        xml = xml[:start] + b"".join(reversed(rows)) + xml[end:]
        return re.sub(rb'<dimension ref="[^"]*"', b'<dimension ref="A1:B2"', xml)

    for name in ("mediaplan.xlsx", "agentur_report.xlsx"):
        change_sheet(q4.folder / name, shuffle)
    result = run(q4.folder)
    assert (result.cells, result.findings) == (expected.cells, expected.findings)


def test_a_year_of_data_stays_below_the_limits(q4):
    for name in ("mediaplan.xlsx", "agentur_report.xlsx"):
        book = openpyxl.load_workbook(q4.folder / name)
        sheet = book.worksheets[0]
        rows = list(sheet.iter_rows(min_row=5, values_only=True))
        for row in rows * 7:
            sheet.append(row)
        book.save(q4.folder / name)
    for name in ("auftraege.csv", "werbetracking.csv", "online_sujets.csv"):
        lines = q4.csv_lines(name)
        q4.write_csv(name, lines + lines[1:] * 7)
    assert run(q4.folder).rows_read["werbetracking.csv"] > 8000


@pytest.mark.parametrize(
    ("name", "column", "label"),
    [("werbetracking.csv", 4, "Sujettext"), ("online_sujets.csv", 3, "Anzeigentext")],
)
def test_long_spot_text_is_named(q4, name, column, label):
    q4.change_field(name, 3, column, "x" * 500)
    run(q4.folder)
    q4.change_field(name, 3, column, "x" * 501)
    assert message(q4.folder) == f"{name}, Zeile 3: „{label}“ hat mehr als 500 Zeichen."


def test_long_cell_is_named(q4):
    q4.set_cell("mediaplan.xlsx", "A5", "x" * 32_767)
    run(q4.folder)
    change_sheet(
        q4.folder / "mediaplan.xlsx",
        lambda xml: re.sub(
            rb'<c r="A6".*?</c>',
            b'<c r="A6" t="str"><v>' + b"x" * 32_768 + b"</v></c>",
            xml,
        ),
    )
    text = message(q4.folder)
    assert text.startswith("mediaplan.xlsx, Blatt „Mediaplan“, Zeile 6: ")
    assert "32767 Zeichen" in text


def test_cells_under_a_merged_range_do_not_count(q4):
    expected = run(q4.folder)
    ranges = b"".join(b'<mergeCell ref="A%d:I%d"/>' % (n, n) for n in (300, 301))
    rows = b"".join(
        b'<row r="%d"><c r="A%d"/><c r="B%d" t="str"><v>Tarkona</v></c></row>' % (n, n, n)
        for n in (300, 301)
    )

    def change(xml: bytes) -> bytes:
        end = b"</sheetData>"
        return xml.replace(end, rows + end + b"<mergeCells>" + ranges + b"</mergeCells>")

    change_sheet(q4.folder / "mediaplan.xlsx", change)
    result = run(q4.folder)
    assert (result.cells, result.findings) == (expected.cells, expected.findings)
    assert result.rows_read == expected.rows_read


def test_too_many_merged_cells_are_rejected(q4):
    ranges = b"<mergeCells>" + b'<mergeCell ref="A1:XFD1048576"/>' * 100_000 + b"</mergeCells>"
    change_sheet(
        q4.folder / "mediaplan.xlsx",
        lambda xml: xml.replace(b"</sheetData>", b"</sheetData>" + ranges),
    )
    assert message(q4.folder) == "mediaplan.xlsx: Die Datei ist keine lesbare Excel-Datei."


@pytest.mark.parametrize("encoding", ["utf-16", "cp037"])
def test_unusual_encoding_is_rejected(q4, encoding):
    head = b'<?xml version="1.0" encoding="cp037"?>' if encoding == "cp037" else b""
    change_sheet(
        q4.folder / "mediaplan.xlsx",
        lambda xml: head + xml.partition(b"?>")[2].decode().encode(encoding),
    )
    assert message(q4.folder) == "mediaplan.xlsx: Die Datei ist keine lesbare Excel-Datei."


UNUSED_PARTS = {
    "power query": ("customXml/item1.xml", "<DataMashup>AAAA</DataMashup>".encode("utf-16")),
    "svg logo": ("xl/media/image1.svg", b'<!DOCTYPE svg PUBLIC "a" "b"><svg/>'),
    "image": ("xl/media/image2.png", b"\x89PNG\r\n\x1a\n" + b"<=" * 300_000),
    "properties": ("docProps/custom.xml", "<Properties/>".encode("utf-16")),
    "comments": ("xl/comments1.xml", "<comments/>".encode("utf-16")),
    "drawing": ("xl/drawings/drawing1.xml", b"<!DOCTYPE x><wsDr/>"),
    "sheet links": ("xl/worksheets/_rels/sheet1.xml.rels", b"<!DOCTYPE x><Relationships/>"),
    "printer": ("xl/printerSettings/printerSettings1.bin", b"\xff\xfe\0<" * 100),
    "pivot cache": ("xl/pivotCache/pivotCacheRecords1.xml", b"<r>" + b"<x/>" * 600_000 + b"</r>"),
    "external link": ("xl/externalLinks/externalLink1.xml", b"<!DOCTYPE x><externalLink/>"),
}


def add_part(path: Path, name: str, content: bytes) -> None:
    with zipfile.ZipFile(path, "a", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, content)


@pytest.mark.parametrize("part", UNUSED_PARTS)
def test_parts_the_reader_does_not_need_change_nothing(q4, part):
    expected = load(q4.folder)
    for name in ("mediaplan.xlsx", "agentur_report.xlsx"):
        add_part(q4.folder / name, *UNUSED_PARTS[part])
    assert load(q4.folder) == expected


def test_real_workbook_extras_change_nothing(q4):
    expected = load(q4.folder)
    path = q4.folder / "mediaplan.xlsx"
    book = openpyxl.load_workbook(path)
    sheet = book.worksheets[0]
    sheet["A5"].comment = Comment("Bitte prüfen", "Controlling")
    chart = BarChart()
    chart.add_data(Reference(sheet, min_col=7, min_row=5, max_row=9))
    sheet.add_chart(chart, "M2")
    book.create_chartsheet("Diagramm").add_chart(BarChart())
    book.create_sheet("Notizen")["A1"] = "intern"
    book.save(path)
    assert "xl/charts/chart1.xml" in zipfile.ZipFile(path).namelist()
    assert load(q4.folder) == expected


def test_workbook_with_other_part_names_is_read(q4):
    expected = load(q4.folder)
    path = q4.folder / "mediaplan.xlsx"
    with zipfile.ZipFile(path) as archive:
        parts = {entry: archive.read(entry) for entry in archive.namelist()}
    with zipfile.ZipFile(path, "w") as archive:
        for entry, content in parts.items():
            for old, new in ((b"sheet1.xml", b"plan.xml"), (b"sharedStrings.xml", b"texte.xml")):
                content = content.replace(old, new)
                entry = entry.replace(old.decode(), new.decode())
            archive.writestr(entry, content)
    assert load(q4.folder) == expected


def test_cell_texts_that_look_like_defined_names_keep_all_rows():
    texts = ["sheetId", "definedNames", "Mitte", "definedNames", "Ende"]
    rows = "".join(
        f'<row r="{row}"><c r="A{row}" t="inlineStr"><is><t>{text}</t></is></c></row>'
        for row, text in enumerate(texts, 1)
    )
    original = io.BytesIO()
    openpyxl.Workbook().save(original)
    changed = io.BytesIO()
    with zipfile.ZipFile(original) as source, zipfile.ZipFile(changed, "w") as target:
        for entry in source.namelist():
            content = source.read(entry)
            if entry == "xl/worksheets/sheet1.xml":
                content, found = re.subn(
                    rb"<sheetData\s*/>|<sheetData>.*</sheetData>",
                    f"<sheetData>{rows}</sheetData>".encode(),
                    content,
                )
                assert found == 1
            target.writestr(entry, content)
    book = openpyxl.load_workbook(plain_workbook("mediaplan.xlsx", changed.getvalue()))
    assert [row[0] for row in book.active.values] == texts


def test_defined_names_are_stripped_from_a_workbook_part_with_another_name():
    original = io.BytesIO()
    book = openpyxl.Workbook()
    book.defined_names["Bereich"] = DefinedName("Bereich", attr_text="Sheet!$A$1")
    book.save(original)
    changed = io.BytesIO()
    with zipfile.ZipFile(original) as source, zipfile.ZipFile(changed, "w") as target:
        for entry in source.namelist():
            content = source.read(entry).replace(b"workbook.xml", b"mappe.xml")
            target.writestr(entry.replace("workbook.xml", "mappe.xml"), content)
    with zipfile.ZipFile(plain_workbook("mediaplan.xlsx", changed.getvalue())) as plain:
        assert b"definedName" not in plain.read("xl/mappe.xml")


NAMES = b'<definedNames><definedName name="Bereich">Erstes!$A$1</definedName></definedNames>'
LINKS = b"http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MAIN = b"http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def workbook_parts(*sheets: str) -> dict[str, bytes]:
    book = openpyxl.Workbook()
    book.active.title = "Erstes"
    for sheet in sheets:
        book.create_sheet(sheet)
    target = io.BytesIO()
    book.save(target)
    with zipfile.ZipFile(target) as source:
        parts = {entry: source.read(entry) for entry in source.namelist()}
    parts["xl/workbook.xml"] = re.sub(
        rb"<definedNames\s*/>|<definedNames>.*</definedNames>", b"", parts["xl/workbook.xml"]
    )
    return parts


def packed(parts: dict[str, bytes]) -> bytes:
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w") as archive:
        for entry, content in parts.items():
            archive.writestr(entry, content)
    return target.getvalue()


def test_workbook_part_inside_the_content_types_is_rejected():
    parts = workbook_parts()
    workbook = parts.pop("xl/workbook.xml")
    sheets = re.search(rb"<sheets>.*</sheets>", workbook)[0]
    parts["_rels/[Content_Types].xml.rels"] = parts.pop("xl/_rels/workbook.xml.rels")
    parts["[Content_Types].xml"] = (
        parts["[Content_Types].xml"]
        .replace(b"/xl/workbook.xml", b"/[Content_Types].xml")
        .replace(b"<Types", b'<Types xmlns:r="' + LINKS + b'"')
        .replace(b"</Types>", sheets + NAMES + b"</Types>")
    )
    with pytest.raises(InputError) as error:
        plain_workbook("mediaplan.xlsx", packed(parts))
    assert str(error.value) == "mediaplan.xlsx: Die Datei ist keine lesbare Excel-Datei."


@pytest.mark.parametrize("names", [b"", NAMES, b"<definedNames/>"])
def test_sheet_called_defined_names_is_kept(names):
    parts = workbook_parts("definedNames", "Letztes")
    parts["xl/workbook.xml"] = parts["xl/workbook.xml"].replace(b"</sheets>", b"</sheets>" + names)
    book = openpyxl.load_workbook(plain_workbook("mediaplan.xlsx", packed(parts)))
    assert book.sheetnames == ["Erstes", "definedNames", "Letztes"]
    assert not book.defined_names


PREFIXED = NAMES.replace(b"<d", b"<x:d").replace(b"</d", b"</x:d")
HIDDEN_NAMES = {
    "prefix": PREFIXED.replace(b"<x:definedNames", b'<x:definedNames xmlns:x="' + MAIN + b'"'),
    "foreign namespace": PREFIXED.replace(b"<x:definedNames", b'<x:definedNames xmlns:x="urn:x"'),
    "attributes": NAMES.replace(b"<definedNames", b"<definedNames\n a='/>' b=\"/definedNames>\""),
    "space in the end tag": NAMES.replace(b"</definedNames>", b"</definedNames\n >"),
    "self-closing first": b'<definedNames a="/>" />' + NAMES,
    "repeated": NAMES + b"<calcPr/>" + NAMES,
    "nested": NAMES.replace(b"</definedNames>", NAMES + b"</definedNames>"),
    "comment before": b"<!-- <definedNames/> </definedNames> -->" + NAMES,
    "comment around the end": NAMES.replace(
        b"<definedName ", b"<!-- </definedNames> --><definedName "
    ),
    "open comment after": NAMES + b"<!-- <definedNames> -->",
    "cdata before": b"<![CDATA[<definedNames></definedNames>]]>" + NAMES,
    "cdata inside": NAMES.replace(b"Erstes!", b"<![CDATA[</definedNames>]]>Erstes!"),
    "instruction": b"<?x <definedNames> ?>" + NAMES + b"<?x </definedNames> ?>",
}


@pytest.mark.parametrize("case", HIDDEN_NAMES)
def test_defined_names_never_reach_the_reader(case):
    parts = workbook_parts("definedNames")
    parts["xl/workbook.xml"] = parts["xl/workbook.xml"].replace(
        b"</sheets>", b"</sheets>" + HIDDEN_NAMES[case]
    )
    book = openpyxl.load_workbook(plain_workbook("mediaplan.xlsx", packed(parts)))
    assert book.sheetnames == ["Erstes", "definedNames"]
    assert not book.defined_names
