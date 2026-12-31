import shutil
from pathlib import Path

import pytest

from macro_rescue import InputError
from macro_rescue.brands.llm import make_resolver
from macro_rescue.engine import run
from macro_rescue.llm import RecordedClient
from macro_rescue.report import compare
from macro_rescue.report.quality import status_quality

ROOT = Path(__file__).parents[2]
PERIODS = ("2026-Q3", "2026-Q4")


def recorded():
    return make_resolver(RecordedClient(ROOT / "recordings"))


@pytest.mark.parametrize("period", PERIODS)
def test_new_engine_is_much_closer_to_the_truth_than_the_macro(period):
    quality = status_quality(ROOT / "data" / period)
    assert set(quality) == {"cells", "macro_wrong", "corrected_wrong", "corrected_wrong_examples"}
    assert quality["cells"] == 672
    assert 0 < quality["corrected_wrong"] * 5 < quality["macro_wrong"]
    assert len(quality["corrected_wrong_examples"]) == quality["corrected_wrong"]


@pytest.mark.parametrize(
    ("period", "macro", "without_model", "with_model"),
    [("2026-Q3", 55, 4, 4), ("2026-Q4", 54, 5, 4)],
)
def test_counts_of_the_delivered_quarters(period, macro, without_model, with_model):
    folder = ROOT / "data" / period
    without, recorded_answers = status_quality(folder), status_quality(folder, recorded())
    assert (without["macro_wrong"], without["corrected_wrong"]) == (macro, without_model)
    assert recorded_answers["corrected_wrong"] == with_model


@pytest.mark.parametrize("period", PERIODS)
def test_a_wrong_status_is_never_a_silent_ok(period):
    for example in status_quality(ROOT / "data" / period)["corrected_wrong_examples"]:
        assert example["corrected"] == "pruefen"
        assert {text["method"] for text in example["texts"]} == {"review"}


@pytest.mark.parametrize("period", PERIODS)
def test_model_answers_never_make_the_status_worse(period):
    folder = ROOT / "data" / period
    without, with_model = status_quality(folder), status_quality(folder, recorded())
    assert with_model["macro_wrong"] == without["macro_wrong"]
    assert with_model["corrected_wrong"] <= without["corrected_wrong"]


@pytest.mark.parametrize("period", PERIODS)
def test_every_wrong_status_names_the_texts_behind_it(period):
    for example in status_quality(ROOT / "data" / period)["corrected_wrong_examples"]:
        assert example["truth"] != example["corrected"]
        assert example["texts"]
        for text in example["texts"]:
            assert text["truth"] != text["found"]
            assert example["key"]["brand"] in (text["truth"], text["found"])


def test_truth_equals_the_engine_when_every_brand_is_written_correctly(tmp_path):
    folder = Path(shutil.copytree(ROOT / "data" / "2026-Q4", tmp_path / "2026-Q4"))
    truth = (folder / "truth.csv").read_text(encoding="utf-8").splitlines()
    brands = {line.split(";")[1]: line.split(";")[2] for line in truth[1:]}
    for name, column, encoding in (
        ("werbetracking.csv", 4, "cp1252"),
        ("online_sujets.csv", 3, "utf-8-sig"),
    ):
        lines = (folder / name).read_text(encoding=encoding).splitlines()
        for index, line in enumerate(lines[1:], 1):
            fields = line.split(";")
            fields[column] = brands[fields[0]] or "Fremd"
            lines[index] = ";".join(fields)
        (folder / name).write_text("\n".join(lines) + "\n", encoding=encoding)
    assert status_quality(folder)["corrected_wrong"] == 0
    assert run(folder).matches


def test_folder_without_truth_is_named(tmp_path):
    folder = Path(shutil.copytree(ROOT / "data" / "2026-Q4", tmp_path / "2026-Q4"))
    (folder / "truth.csv").unlink()
    with pytest.raises(InputError, match=r"truth\.csv"):
        status_quality(folder)


@pytest.mark.parametrize("resolver", [None, recorded()], ids=["without_model", "with_model"])
def test_every_changed_cell_of_the_delivered_quarters_has_a_named_cause(resolver):
    runs = {p: compare.fix_runs(run, ROOT / "data" / p, resolver) for p in PERIODS}
    summary = compare.comparison(runs)
    assert [share["combined"] for share in summary["attribution"]] == [0, 0]
    assert "combined" not in {entry["rule"] for entry in summary["fixes"]}
    assert sum(entry["cells_changed"] for entry in summary["fixes"]) == summary["total_changed"]
    assert summary["total_changed"] > 0
