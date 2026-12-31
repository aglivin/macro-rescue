import zipfile

import pytest

from macro_rescue.reader import Button, ReaderError, extract

from .helpers import FIXTURES, SMALL


@pytest.fixture(scope="module")
def small():
    return extract(SMALL)


@pytest.mark.parametrize("name", ["Haupt", "Alt"])
def test_lines_equal_the_source(small, name):
    source = (FIXTURES / f"{name}.bas").read_text(encoding="utf-8")
    assert small.module(name).lines == tuple(source.splitlines())


def test_empty_document_modules_are_left_out(small):
    assert [m.name for m in small.modules] == ["Haupt", "Alt"]


def test_sheets_and_buttons(small):
    assert [(s.name, s.visibility) for s in small.sheets] == [
        ("Daten", "visible"),
        ("Ergebnis", "hidden"),
        ("tmp", "veryHidden"),
    ]
    assert small.buttons == (Button("Daten", "Los & weiter", "Start"),)


def test_site_shape(small):
    data = small.to_dict()
    assert [(m["name"], m["dead"]) for m in data["modules"]] == [("Haupt", False), ("Alt", True)]
    assert data["modules"][0]["lines"][4] == "Sub Start()"
    assert data["calls"][0] == {
        "from": "Haupt.Start",
        "to": "Haupt.Farbe",
        "module": "Haupt",
        "line": 16,
    }


def test_shape_with_macro_in_a_drawing(tmp_path):
    changed = tmp_path / "form.xlsm"
    shape = '<xdr:sp macro="[0]!Haupt.Start"><a:t>Los</a:t></xdr:sp><xdr:sp macro=""></xdr:sp>'
    with zipfile.ZipFile(SMALL) as old, zipfile.ZipFile(changed, "w") as new:
        for name in old.namelist():
            data = old.read(name)
            if name == "xl/worksheets/_rels/sheet1.xml.rels":
                data = data.replace(b"vmlDrawing1.vml", b"drawing1.xml")
            new.writestr(name, data)
        new.writestr("xl/drawings/drawing1.xml", shape)
    assert extract(changed).buttons == (Button("Daten", "Los", "Haupt.Start"),)


def test_unreadable_files_have_a_clear_message(tmp_path):
    with pytest.raises(ReaderError, match=r"fehlt\.xlsm: Datei nicht gefunden"):
        extract(tmp_path / "fehlt.xlsm")
    (tmp_path / "text.xlsm").write_text("kein zip")
    with pytest.raises(ReaderError, match="keine lesbare Excel-Datei"):
        extract(tmp_path / "text.xlsm")
    with zipfile.ZipFile(SMALL) as old, zipfile.ZipFile(tmp_path / "ohne.xlsm", "w") as new:
        for name in old.namelist():
            if "vbaProject" not in name:
                new.writestr(name, old.read(name))
    with pytest.raises(ReaderError, match="enthält keine Makros"):
        extract(tmp_path / "ohne.xlsm")
