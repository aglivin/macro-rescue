import time
from pathlib import Path

from ..brands import Resolver
from ..contracts import CellKey, RunResult
from ..errors import InputError
from .cells import evaluate
from .collect import Collector
from .findings import build
from .golden import compare_with_golden
from .load import load
from .rulebook import rulebook
from .weeks import quarter

MISTAKES = frozenset({"R01", "R03", "R08", "R11"})
METHOD = "M01"
FIXES = MISTAKES | {METHOD}
PROFILES = {"legacy": frozenset(), "corrected": FIXES}

__all__ = ["FIXES", "METHOD", "MISTAKES", "InputError", "compare_with_golden", "run"]


def run(
    folder: Path,
    profile: str = "corrected",
    fixes: frozenset[str] | None = None,
    resolver: Resolver | None = None,
) -> RunResult:
    if profile not in PROFILES:
        raise ValueError(f"Unbekanntes Profil: {profile}")
    active = PROFILES[profile] if fixes is None else frozenset(fixes)
    if active - FIXES:
        raise ValueError(f"Unbekannte Korrektur: {', '.join(sorted(active - FIXES))}")
    if METHOD in active:
        active |= frozenset(rulebook()[METHOD]["includes"])
    started = time.perf_counter()
    inputs = load(folder)
    weeks = quarter(inputs.period)
    collected = Collector(inputs, weeks, active, strict=profile == "corrected").run(resolver)
    cells = [
        evaluate(CellKey(inputs.period, *place), slot, active)
        for place, slot in collected.slots.items()
    ]
    return RunResult(
        period=inputs.period,
        profile=profile,
        cells=tuple(cells),
        findings=build(cells, collected.slots, collected.unclear),
        matches=tuple(collected.matches),
        rows_read=inputs.rows_read,
        seconds=time.perf_counter() - started,
        skipped=tuple(collected.skipped),
    )
