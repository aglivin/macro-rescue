import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ValidationError

from .azure import AzureClient
from .client import DEFAULT_MODEL, LlmUnavailable


class MissingRecording(LookupError):
    pass


class RecordingFailed(RuntimeError):
    """The model gave no answer to record; never replaced by a fallback."""


def recording_key(task: str, model: str, prompt: str, schema: type[BaseModel]) -> str:
    parts = [task, model, prompt, schema.model_json_schema()]
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def _path(folder: Path, task: str, key: str) -> Path:
    return folder / f"{task}-{key[:16]}.json"


class RecordedClient:
    def __init__(self, folder: Path = Path("recordings"), model: str = DEFAULT_MODEL):
        self.folder = folder
        self.model = model
        self.used: dict[str, dict] = {}

    def ask[T: BaseModel](self, task: str, prompt: str, schema: type[T]) -> T:
        path = _path(self.folder, task, recording_key(task, self.model, prompt, schema))
        if not path.exists():
            raise MissingRecording(
                f"No recording {path.name} for task '{task}' with model {self.model}: "
                "the prompt or the schema changed. Record it again with the live model."
            )
        try:
            recording = json.loads(path.read_text("utf-8"))
            answer = schema.model_validate(recording["answer"])
        except (ValidationError, ValueError, KeyError) as error:
            raise LlmUnavailable(f"Recording {path.name} is damaged") from error
        self.used[path.name] = recording
        return answer


class RecordingClient:
    def __init__(self, client: AzureClient, folder: Path = Path("recordings")):
        self.client = client
        self.folder = folder

    def ask[T: BaseModel](self, task: str, prompt: str, schema: type[T]) -> T:
        try:
            reply = self.client.reply(task, prompt, schema)
        except LlmUnavailable as error:
            raise RecordingFailed(str(error)) from error
        key = recording_key(task, self.client.model, prompt, schema)
        recording = {
            "key": key,
            "task": task,
            "model": reply.model,
            "recorded_on": datetime.now(UTC).date().isoformat(),
            "tokens_in": reply.tokens_in,
            "tokens_out": reply.tokens_out,
            "answer": reply.answer.model_dump(mode="json"),
        }
        self.folder.mkdir(parents=True, exist_ok=True)
        text = json.dumps(recording, ensure_ascii=False, indent=2) + "\n"
        _path(self.folder, task, key).write_text(text, "utf-8")
        return reply.answer
