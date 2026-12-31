from ..contracts import Cell, CellKey
from .collect import ONLINE, Slot
from .rulebook import levy_factor, rulebook, tolerance

PARTS = ("plan", "order", "agency", "tracking")
OK, CHECK, MISSING = "ok", "pruefen", "fehlt"


def _status(medium: str, plan: float, order: float, agency: float, tracking: float) -> str:
    if agency == 0:
        return MISSING if order > 0 or tracking > 0 else CHECK
    if plan == 0 or order == 0:
        return CHECK
    limit = tolerance(medium)
    if abs(agency - order) / order > limit:
        return CHECK
    if tracking > 0 and medium != ONLINE and abs(tracking - agency) / agency > limit:
        return CHECK
    return OK


def _touched(
    slot: Slot, medium: str, rounded: dict[str, float], status: str, fixes: frozenset[str]
) -> set[str]:
    filled = {part for part, value in slot.sums.items() if value}
    offline = medium != ONLINE
    compared = rounded["order"] or (rounded["tracking"] and offline)
    checks = {
        "R02": "tracking" in filled and "M01" not in fixes,
        "R04": rounded["agency"] and compared,
        "R05": "plan" in filled,
        "R06": levy_factor(medium) != 1 and filled - {"agency"},
        "R07": "tracking" in filled and offline,
        "R10": True,
        "R13": status == OK,
        "R14": any(not value.is_integer() for value in slot.sums.values()),
    }
    return {rule for rule, applies in checks.items() if applies}


def _rounded(slot: Slot, medium: str) -> dict[str, float]:
    raw = {part: slot.sums.get(part, 0.0) for part in PARTS}
    levy = levy_factor(medium)
    factor = rulebook()["R07"]["factor"]
    return {
        "plan": float(round(raw["plan"] * levy)),
        "order": float(round(raw["order"] * levy)),
        "agency": float(round(raw["agency"])),
        "tracking": raw["tracking"]
        if medium == ONLINE
        else float(round(raw["tracking"] * factor * levy)),
    }


def evaluate(key: CellKey, slot: Slot, fixes: frozenset[str]) -> Cell:
    empty = rulebook()["R10"]["empty_status"]
    skip = rulebook()["R12"]
    if key.brand == skip["brand"] and key.kw < skip["before_week"]:
        rules = slot.rules | ({"R12"} if slot.sums else set())
        return Cell(key, None, None, None, None, empty, tuple(sorted(rules)))
    rounded = _rounded(slot, key.media)
    shown = {part: value if value > 0 else slot.sums.get(part) for part, value in rounded.items()}
    if not any(rounded.values()):
        return Cell(key, **shown, status=empty, rules=tuple(sorted(slot.rules)))
    status = _status(key.media, **rounded)
    rules = slot.rules | _touched(slot, key.media, rounded, status, fixes)
    return Cell(key, **shown, status=status, rules=tuple(sorted(rules)))
