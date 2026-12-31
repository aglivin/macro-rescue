from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel

DEFAULT_MODEL = "gpt-5.4-mini"


class LlmUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Reply[T: BaseModel]:
    answer: T
    model: str
    tokens_in: int
    tokens_out: int


class Client(Protocol):
    def ask[T: BaseModel](self, task: str, prompt: str, schema: type[T]) -> T: ...
