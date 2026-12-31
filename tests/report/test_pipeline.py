import shutil
from pathlib import Path

import pytest

from macro_rescue.llm import MissingRecording
from macro_rescue.report import pipeline

ROOT = Path(__file__).parents[2]


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    target = Path(shutil.copytree(ROOT / "data" / "2026-Q4", tmp_path / "2026-Q4"))
    line = "T-X;01.12.2026;Kino;Ost;Trakonia im Regal;900,00\r\n"
    with (target / "werbetracking.csv").open("ab") as handle:
        handle.write(line.encode("cp1252"))
    return target


def test_new_text_without_recording_goes_to_review(folder):
    matches = pipeline.run(folder).matches
    assert [m.method for m in matches if m.text == "Trakonia im Regal"] == ["review"]


def test_new_text_without_recording_is_loud_in_strict_mode(folder):
    with pytest.raises(MissingRecording, match="Record it again"):
        pipeline.run(folder, llm="recorded")
