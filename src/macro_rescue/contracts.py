from dataclasses import dataclass, fields, is_dataclass
from typing import Any


def _plain(value: Any) -> Any:
    if is_dataclass(value):
        return {f.name: _plain(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, tuple | list):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    return value


class Contract:
    def to_dict(self) -> dict[str, Any]:
        return _plain(self)


@dataclass(frozen=True)
class SourceRef(Contract):
    file: str
    sheet: str | None
    row: int
    excerpt: str


@dataclass(frozen=True)
class CellKey(Contract):
    period: str
    brand: str
    media: str
    kw: int


@dataclass(frozen=True)
class Cell(Contract):
    key: CellKey
    plan: float | None
    order: float | None
    agency: float | None
    tracking: float | None
    status: str
    rules: tuple[str, ...]


@dataclass(frozen=True)
class Finding(Contract):
    id: str
    type: str
    severity: str
    key: CellKey
    expected: float | None
    actual: float | None
    deviation_pct: float | None
    text_de: str
    text_en: str
    sources: tuple[SourceRef, ...]
    text_ru: str = ""


@dataclass(frozen=True)
class Rule(Contract):
    id: str
    title_de: str
    title_en: str
    what_de: str
    what_en: str
    kind: str
    module: str
    line_from: int
    line_to: int
    quote: str
    decision: str


@dataclass(frozen=True)
class BrandMatch(Contract):
    source: SourceRef
    text: str
    brand: str | None
    method: str
    score: float
    reason: str
    quote: str = ""


@dataclass(frozen=True)
class Skipped(Contract):
    source: SourceRef
    reason: str


@dataclass(frozen=True)
class RunResult(Contract):
    period: str
    profile: str
    cells: tuple[Cell, ...]
    findings: tuple[Finding, ...]
    matches: tuple[BrandMatch, ...]
    rows_read: dict[str, int]
    seconds: float
    skipped: tuple[Skipped, ...] = ()
