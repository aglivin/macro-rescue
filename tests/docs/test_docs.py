import importlib.util
import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REPO_URL = "https://github.com/aglivin/macro-rescue/"
DOCUMENTS = [ROOT / "README.md", ROOT / "README.de.md", *sorted((ROOT / "docs").rglob("*.md"))]
SVGS = sorted((ROOT / "docs").rglob("*.svg"))
SPECS = sorted((ROOT / "docs" / "diagrams" / "specs").glob("*.json"))
SVG_NS = "{http://www.w3.org/2000/svg}"
DIAGRAMS = ("architecture", "proof", "microsoft", "llm-guard")

spec_ = importlib.util.spec_from_file_location("fill_numbers", ROOT / "tools" / "fill_numbers.py")
fill_numbers = importlib.util.module_from_spec(spec_)
spec_.loader.exec_module(fill_numbers)


def links(text: str) -> list[str]:
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    markdown = re.findall(r"\]\(([^)\s]+)\)", prose)
    html = re.findall(r'(?:src|srcset|href)="([^"]+)"', prose)
    return markdown + html


def local_target(document: Path, link: str) -> Path | None:
    if link.startswith(REPO_URL):
        match = re.match(r"(?:blob|tree)/main/(.+)", link.removeprefix(REPO_URL))
        return ROOT / match[1] if match else None
    if re.match(r"[a-z]+:|#", link):
        return None
    return document.parent / re.split(r"[#?]", link)[0]


def test_expected_documents_and_diagrams_exist():
    names = {path.relative_to(ROOT).as_posix() for path in [*DOCUMENTS, *SVGS]}
    pages = "architecture method rules testing runbook limits decisions handover"
    wanted = {f"docs/{page}.md" for page in pages.split()}
    wanted |= {
        f"docs/diagrams/{name}{language}.svg" for name in DIAGRAMS for language in ("", ".de")
    }
    wanted |= {"docs/assets/banner-light.svg", "docs/assets/banner-dark.svg", "README.de.md"}
    assert wanted <= names


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda p: p.name)
def test_relative_links_exist(document):
    broken = [
        link
        for link in links(document.read_text(encoding="utf-8"))
        if (target := local_target(document, link)) and not target.exists()
    ]
    assert broken == []


@pytest.mark.parametrize("svg", SVGS, ids=lambda p: p.name)
def test_svg_parses_and_links_exist(svg):
    root = ET.fromstring(svg.read_text(encoding="utf-8"))
    for anchor in root.iter(f"{SVG_NS}a"):
        target = local_target(svg, anchor.get("href"))
        assert target and target.exists(), anchor.get("href")


@pytest.mark.parametrize("path", SPECS, ids=lambda p: p.stem)
def test_every_box_links_to_code_and_text_fits(path):
    diagrams = ROOT / "docs" / "diagrams"
    style = json.loads((diagrams / "style.json").read_text(encoding="utf-8"))
    spec = json.loads(path.read_text(encoding="utf-8"))
    fonts = style["fonts"]
    for node in spec["nodes"]:
        assert (ROOT / node["href"].split("/", 2)[2]).exists(), node["href"]
        room = node["w"] - fonts["pad_left"] - fonts["pad_right"]
        for text, size in ((node["title"], "title"), (node["subtitle"], "subtitle")):
            assert len(text) * fonts["char_width"] * fonts[size] <= room, text
        assert node["x"] + node["w"] <= spec["width"], node["id"]


def test_diagrams_are_up_to_date(tmp_path):
    diagrams = ROOT / "docs" / "diagrams"
    shutil.copytree(diagrams, tmp_path, dirs_exist_ok=True)
    build_spec = importlib.util.spec_from_file_location("build", diagrams / "build.py")
    build = importlib.util.module_from_spec(build_spec)
    build_spec.loader.exec_module(build)
    style = json.loads((diagrams / "style.json").read_text(encoding="utf-8"))
    for path in SPECS:
        spec = json.loads(path.read_text(encoding="utf-8"))
        assert build.build(spec, style) == (diagrams / f"{path.stem}.svg").read_text("utf-8")


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda p: p.name)
def test_numbers_are_generated(document):
    text = document.read_text(encoding="utf-8")
    german = document.name.endswith(".de.md")
    assert fill_numbers.fill(text, fill_numbers.numbers(ROOT), german) == text


def test_no_number_is_missing():
    values = fill_numbers.numbers(ROOT)
    for document in DOCUMENTS:
        text = document.read_text(encoding="utf-8")
        used = {match[2] for match in fill_numbers.MARKER.finditer(text)}
        assert [name for name in used if values[name] is None] == [], document.name


def test_every_readme_has_markers():
    for name in ("README.md", "README.de.md"):
        assert "<!-- n:golden_q3 -->" in (ROOT / name).read_text(encoding="utf-8")


def comparison_file(root: Path) -> None:
    data = root / "site" / "data"
    data.mkdir(parents=True)
    comparison = {
        "periods": [{"period": "2026-Q3", "cells": 1344, "different": 64}],
        "fixes": [{"rule": "R01", "cells_changed": 51}],
        "total_changed": 64,
    }
    (data / "comparison.json").write_text(json.dumps(comparison), encoding="utf-8")


def test_a_number_without_a_source_is_an_error(tmp_path):
    values = fill_numbers.numbers(tmp_path)
    with pytest.raises(ValueError, match="fix_R01"):
        fill_numbers.fill("a <!-- n:fix_R01 -->7<!-- /n -->", values, german=False)


def test_numbers_follow_the_language(tmp_path):
    comparison_file(tmp_path)
    values = fill_numbers.numbers(tmp_path)
    text = "<!-- n:compared -->0<!-- /n -->"
    assert "1,344" in fill_numbers.fill(text, values, german=False)
    assert "1.344" in fill_numbers.fill(text, values, german=True)


@pytest.mark.parametrize("name", ["README.md", "README.de.md"])
def test_reader_result_shows_its_false_alarms_and_its_spread(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    for number in ("false_alarms", "runs", "found_min", "found_max"):
        assert f"<!-- n:reader_{number} -->" in text


@pytest.mark.parametrize("name", ["proof", "proof.de"])
def test_proof_diagram_shows_every_change_and_marks_the_method(name):
    spec = json.loads((ROOT / "docs/diagrams/specs" / f"{name}.json").read_text("utf-8"))
    colors = {node["id"]: node["color"] for node in spec["nodes"]}
    assert colors["m01"] != colors["r01"] == colors["r03"] == colors["r08"] == colors["r11"]


def test_unknown_key_is_an_error():
    with pytest.raises(KeyError):
        fill_numbers.fill("<!-- n:nope -->1<!-- /n -->", {}, german=False)


def layout(spec: dict) -> list:
    return [(node["id"], node["x"], node["y"], node["href"]) for node in spec["nodes"]]


@pytest.mark.parametrize("name", DIAGRAMS)
def test_german_diagram_has_the_same_layout(name):
    specs = ROOT / "docs" / "diagrams" / "specs"
    english = json.loads((specs / f"{name}.json").read_text(encoding="utf-8"))
    german = json.loads((specs / f"{name}.de.json").read_text(encoding="utf-8"))
    assert layout(german) == layout(english)
    assert german["edges"] == english["edges"]


@pytest.mark.parametrize("path", SPECS, ids=lambda p: p.stem)
def test_no_arrow_points_against_the_reading_direction(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    nodes = {node["id"]: node for node in spec["nodes"]}
    for edge in spec["edges"]:
        start, end = nodes[edge["from"]], nodes[edge["to"]]
        dropped = edge.get("drop")
        assert dropped or end["x"] >= start["x"], edge
        assert end["y"] + end["h"] > start["y"], edge


@pytest.mark.parametrize("path", SPECS, ids=lambda p: p.stem)
def test_every_edge_has_an_arrow_head(path):
    spec = json.loads(path.read_text(encoding="utf-8"))
    svg = ET.fromstring((ROOT / "docs" / "diagrams" / f"{path.stem}.svg").read_text("utf-8"))
    edges = [p for p in svg.iter(f"{SVG_NS}path") if "edge" in p.get("class", "").split()]
    assert len(edges) == len(spec["edges"])
    assert all(p.get("marker-end", "").startswith("url(#head") for p in edges)


@pytest.mark.parametrize("name, suffix", [("README.md", ""), ("README.de.md", ".de")])
def test_readme_shows_the_diagrams_in_its_language(name, suffix):
    text = (ROOT / name).read_text(encoding="utf-8")
    for diagram in DIAGRAMS:
        assert f"docs/diagrams/{diagram}{suffix}.svg" in text


def test_architecture_comes_before_the_first_section():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert text.index("docs/diagrams/architecture.svg") < text.index("## The problem")


@pytest.mark.parametrize("name", ["microsoft", "microsoft.de"])
def test_only_the_copilot_agent_is_marked_as_not_run(name):
    spec = json.loads((ROOT / "docs/diagrams/specs" / f"{name}.json").read_text("utf-8"))
    assert [node["id"] for node in spec["nodes"] if node["color"] == "human"] == ["copilot"]
