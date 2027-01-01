import csv
import re
from pathlib import Path

import pytest

from macro_rescue.brands.llm import make_resolver
from macro_rescue.contracts import BrandMatch
from macro_rescue.engine import run
from macro_rescue.llm import LlmUnavailable

DATA = Path(__file__).parents[2] / "data"
TYPES = {
    "fehlt_im_report",
    "nicht_beauftragt",
    "nicht_geplant",
    "getrackt_nicht_gemeldet",
    "abweichung",
    "betrag_unlesbar",
}
TRAPS = {
    "agentur_luecke": "fehlt_im_report",
    "nicht_beauftragt": "nicht_beauftragt",
    "nicht_geplant": "nicht_geplant",
    "nur_getrackt": "getrackt_nicht_gemeldet",
    "abweichung_22": "abweichung",
}


@pytest.fixture(scope="module", params=["2026-Q3", "2026-Q4"])
def result(request):
    return run(DATA / request.param)


def truth(period):
    with (DATA / period / "truth.csv").open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def place(finding):
    return finding.key.brand, finding.key.media, finding.key.kw


def test_all_types_are_found_with_unique_ids(result):
    assert {f.type for f in result.findings} == TYPES
    assert len({f.id for f in result.findings}) == len(result.findings)
    assert [f.id for f in run(DATA / result.period).findings] == [f.id for f in result.findings]


def test_every_planted_case_is_found(result):
    found = {(f.type, *place(f)) for f in result.findings}
    for row in truth(result.period):
        if row["Falle"] in TRAPS:
            brand, media, kw = row["ID"].split("|")
            assert (TRAPS[row["Falle"]], brand, media, int(kw)) in found


def test_every_open_cell_has_a_finding_and_no_green_cell_has_a_deviation(result):
    keys = {f.key for f in result.findings if f.type != "betrag_unlesbar"}
    assert keys == {c.key for c in result.cells if c.status in ("pruefen", "fehlt")}


def test_findings_are_sorted_and_cite_real_rows(result):
    levels = ["hoch", "mittel", "niedrig"]
    order = [levels.index(f.severity) for f in result.findings]
    assert order == sorted(order)
    for finding in result.findings:
        assert finding.sources
        for text in (finding.text_de, finding.text_en, finding.text_ru):
            assert finding.key.brand in text
        for source in finding.sources:
            assert len(source.excerpt) <= 160
            if source.file.endswith(".csv"):
                encoding = "utf-8-sig" if source.file == "online_sujets.csv" else "cp1252"
                lines = (DATA / result.period / source.file).read_text(encoding).splitlines()
                first = lines[source.row - 1].split(";")[0]
                assert source.excerpt.startswith(first)


def test_the_russian_text_has_the_numbers_of_the_german_one_and_no_german_words(result):
    def numbers(text):
        return sorted(re.findall(r"\d+(?:,\d+)?", re.sub(r"(?<=\d)[.\u00a0](?=\d{3})", "", text)))

    for finding in result.findings:
        assert numbers(finding.text_ru) == numbers(finding.text_de), finding.id
        words = re.sub(r"\S+\.(?:csv|xlsx)|«[^»]*»|" + finding.key.brand, "", finding.text_ru)
        assert re.findall(r"[A-Za-zÄÖÜäöüß]+", words) == [], finding.text_ru


def test_sources_of_a_deviation_add_up(result):
    for finding in result.findings:
        if not finding.id.endswith("abweichung-agency"):
            continue
        orders = [s for s in finding.sources if s.file == "auftraege.csv"]
        total = sum(float(s.excerpt.split(" | ")[5].replace(",", ".")) for s in orders)
        levy = 1 if finding.key.media == "Online" else 1.05
        assert round(total * levy) == finding.expected


def test_unreadable_amounts_are_the_planted_ones(result):
    planted = {r["ID"] for r in truth(result.period) if r["Falle"] == "betrag_unlesbar"}
    unreadable = [f for f in result.findings if f.type == "betrag_unlesbar"]
    assert {f.sources[0].excerpt.split(" | ")[0] for f in unreadable} == planted


@pytest.mark.parametrize("value", ["k.A.", "", "-500,00"])
@pytest.mark.parametrize("name", ["auftraege.csv", "werbetracking.csv"])
def test_amount_that_does_not_count_is_reported(q4, name, value):
    column = 5
    lines = q4.csv_lines(name)
    row = next(n for n, line in enumerate(lines, 1) if "Kestrin" in line)
    q4.change_field(name, row, column, value)
    hits = [
        f
        for f in run(q4.folder).findings
        if f.type == "betrag_unlesbar" and (f.sources[0].file, f.sources[0].row) == (name, row)
    ]
    assert len(hits) == 1
    assert f"Zeile {row}" in hits[0].text_de


@pytest.mark.parametrize(
    ("name", "place"),
    [("mediaplan.xlsx", "G5"), ("mediaplan.xlsx", "H5"), ("agentur_report.xlsx", "E2")],
)
@pytest.mark.parametrize("value", ["k.A.", None])
def test_unreadable_workbook_amount_is_reported(q4, name, place, value):
    q4.set_cell(name, place, value)
    found = [
        f
        for f in run(q4.folder).findings
        if f.type == "betrag_unlesbar" and f.sources[0].file == name
    ]
    assert [f.sources[0].row for f in found] == [int(place[1:])]


def test_unreadable_report_amount_is_not_called_missing(q4):
    q4.set_cell("agentur_report.xlsx", "E2", "k.A.")
    found = [f.type for f in run(q4.folder).findings if place(f) == ("Brauwin", "Kino", 40)]
    assert found == ["betrag_unlesbar"]


def test_german_thousands_change_nothing(q4):
    expected = run(q4.folder).cells
    lines = q4.csv_lines("auftraege.csv")
    row = next(n for n, line in enumerate(lines, 1) if ";4166,70;" in line)
    q4.change_field("auftraege.csv", row, 5, "4.166,70")
    assert run(q4.folder).cells == expected


def test_macro_carries_the_last_amount_over(q4, pick):
    q4.append("werbetracking.csv", "T-X;30.12.2026;Kino;Ost;Fremde Firma;10000,00")
    q4.append("werbetracking.csv", "T-Y;30.12.2026;Kino;Ost;Sorvelin Shampoo;k.A.")
    assert pick(run(q4.folder, profile="legacy"), "Sorvelin", "Kino", 53).tracking == 6510
    fixed = run(q4.folder, profile="legacy", fixes=frozenset({"R11"}))
    assert pick(fixed, "Sorvelin", "Kino", 53).tracking is None


@pytest.mark.parametrize("status", ["Storno", "STORNIERT", " storniert ", "Stornierung", "storn."])
def test_all_cancel_spellings_are_ignored(q4, pick, status):
    fields = q4.change_field("auftraege.csv", 2, 6, status)
    key = fields[2], fields[3], int(fields[4])
    assert pick(run(q4.folder), *key).order is None
    assert pick(run(q4.folder, profile="legacy"), *key).order is not None


def test_resolver_answers_are_counted_and_an_offline_model_does_not_stop_the_run(q4):
    def answer(batch):
        return [BrandMatch(s, t, "Brenhof", "llm", 0.9, "Test") for s, t in batch]

    class Offline:
        def ask(self, task, prompt, schema):
            raise LlmUnavailable("offline")

    assert any(m.method == "llm" for m in run(q4.folder, resolver=answer).matches)
    assert run(q4.folder, resolver=make_resolver(Offline())).cells == run(q4.folder).cells
