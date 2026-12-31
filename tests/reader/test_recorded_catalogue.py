import importlib.util
import json
from pathlib import Path

import pytest

from macro_rescue.llm import RecordedClient
from macro_rescue.reader import build_catalogue, extract, final_rules, load_review, load_truth

ROOT = Path(__file__).parents[2]
SPEC = importlib.util.spec_from_file_location("score_reader", ROOT / "tools" / "score_reader.py")
score_reader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(score_reader)


@pytest.mark.parametrize("case", score_reader.CASES, ids=lambda case: case.name)
def test_replay_gives_the_published_score(case):
    published = json.loads(score_reader.SCORE.read_text("utf-8"))[case.name]["last_run"]
    replayed = score_reader.measure(case, RecordedClient(case.recordings))
    replayed |= score_reader.usage(case.recordings)
    assert {name: published[name] for name in replayed} == replayed


def test_the_review_turns_the_proposals_into_the_final_rules():
    case = score_reader.CASES[0]
    workbook = extract(case.workbook)
    report = build_catalogue(workbook, RecordedClient(case.recordings))
    rules = final_rules(workbook, report, load_review(ROOT / "legacy" / "review.yaml"))
    truths = load_truth(case.truth)
    assert [(rule.id, rule.kind) for rule in rules] == [(t.id, t.kind) for t in truths]
    decisions = {"mistake": "fixed", "question": "open", "dead": "removed", "rule": "kept"}
    decided = {rule.id: rule.decision for rule in rules}
    assert decided.pop("R02") == "replaced"
    assert decided == {t.id: decisions[t.kind] for t in truths if t.id != "R02"}


def test_a_resumed_run_counts_the_replayed_answers():
    case = score_reader.CASES[1]

    class Live:
        model = "gpt-5.4-mini"

    client = score_reader.ResumingClient(Live(), case.recordings)
    score_reader.measure(case, client)
    assert client.replayed == score_reader.usage(case.recordings)["calls"]
