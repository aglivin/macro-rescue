import json
from pathlib import Path

import pytest
from pydantic import BaseModel, create_model

from macro_rescue.llm import (
    DEFAULT_MODEL,
    LlmUnavailable,
    MissingRecording,
    RecordedClient,
    RecordingClient,
    Reply,
    recording_key,
)

from .example import PROMPT, TASK, CapitalAnswer

RECORDINGS = Path(__file__).parents[2] / "recordings"


class FakeAzure:
    model = DEFAULT_MODEL

    def __init__(self):
        self.calls = 0

    def reply(self, task, prompt, schema):
        self.calls += 1
        answer = schema(capital="Wien", river="Donau")
        return Reply(answer, "gpt-5.4-mini-2026-03-17", 30, 9)


def test_recorded_answer_is_replayed(tmp_path):
    live = RecordingClient(FakeAzure(), tmp_path)
    first = live.ask(TASK, PROMPT, CapitalAnswer)
    assert RecordedClient(tmp_path).ask(TASK, PROMPT, CapitalAnswer) == first


def test_recording_file_holds_model_date_tokens_and_answer(tmp_path):
    RecordingClient(FakeAzure(), tmp_path).ask(TASK, PROMPT, CapitalAnswer)
    [path] = tmp_path.glob("example-*.json")
    data = json.loads(path.read_text("utf-8"))
    assert data["model"] == "gpt-5.4-mini-2026-03-17"
    assert data["recorded_on"]
    assert (data["tokens_in"], data["tokens_out"]) == (30, 9)
    assert data["answer"] == {"capital": "Wien", "river": "Donau"}


def test_client_remembers_the_recordings_it_used(tmp_path):
    RecordingClient(FakeAzure(), tmp_path).ask(TASK, PROMPT, CapitalAnswer)
    client = RecordedClient(tmp_path)
    assert client.used == {}
    for _ in range(2):
        client.ask(TASK, PROMPT, CapitalAnswer)
    [recording] = client.used.values()
    assert recording["tokens_in"] == 30


def test_missing_recording_says_what_to_do(tmp_path):
    with pytest.raises(MissingRecording, match=r"'example'.*Record it again"):
        RecordedClient(tmp_path).ask(TASK, PROMPT, CapitalAnswer)


def test_missing_recording_is_not_a_model_failure():
    assert not issubclass(MissingRecording, LlmUnavailable)


def test_key_changes_with_every_input():
    other = create_model("CapitalAnswer", __base__=BaseModel, capital=(str, ...))
    keys = {
        recording_key(TASK, DEFAULT_MODEL, PROMPT, CapitalAnswer),
        recording_key("other", DEFAULT_MODEL, PROMPT, CapitalAnswer),
        recording_key(TASK, "other", PROMPT, CapitalAnswer),
        recording_key(TASK, DEFAULT_MODEL, PROMPT + " ", CapitalAnswer),
        recording_key(TASK, DEFAULT_MODEL, PROMPT, other),
    }
    assert len(keys) == 5


@pytest.mark.parametrize("answer", [{"capital": "Wien"}, None])
def test_damaged_recording_is_unavailable(tmp_path, answer):
    RecordingClient(FakeAzure(), tmp_path).ask(TASK, PROMPT, CapitalAnswer)
    [path] = tmp_path.glob("*.json")
    path.write_text(json.dumps(json.loads(path.read_text("utf-8")) | {"answer": answer}), "utf-8")
    with pytest.raises(LlmUnavailable, match=path.name):
        RecordedClient(tmp_path).ask(TASK, PROMPT, CapitalAnswer)


def test_real_recorded_answer_replays_offline():
    answer = RecordedClient(RECORDINGS).ask(TASK, PROMPT, CapitalAnswer)
    assert answer.capital in {"Vienna", "Wien"}
    assert answer.river in {"Danube", "Donau"}
