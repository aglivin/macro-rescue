from collections.abc import Callable
from pathlib import Path

FIXES = ("R01", "R03", "M01", "R08", "R11")
BASE = {"R01": "legacy", "R03": "legacy", "M01": "R03", "R08": "legacy", "R11": "legacy"}
AMOUNTS = ("plan", "order", "agency", "tracking")
VALUES = (*AMOUNTS, "status")
SHARED = ("overlap", "combined")
NAMES = {
    "R01": (
        "mistake",
        "Kalenderwoche beginnt am Montag",
        "The week starts on Monday",
        "Неделя начинается с понедельника",
    ),
    "R03": (
        "mistake",
        "Sonderfall BRENNHOF entfernt",
        "Special case BRENNHOF removed",
        "Особый случай BRENNHOF убран",
    ),
    "M01": (
        "method",
        "Neue Markenerkennung",
        "New brand recognition",
        "Новое распознавание марок",
    ),
    "R08": (
        "mistake",
        "Alle Stornos erkannt",
        "All cancelled orders recognised",
        "Все отменённые заказы распознаны",
    ),
    "R11": (
        "mistake",
        "Unlesbarer Betrag wird nicht ersetzt",
        "Unreadable amount is not replaced",
        "Нечитаемая сумма не подменяется",
    ),
    "overlap": (
        "shared",
        "Mehrere Änderungen in derselben Zelle",
        "Several changes in one cell",
        "Несколько изменений в одной ячейке",
    ),
    "combined": (
        "shared",
        "Nur im Zusammenspiel",
        "Only in combination",
        "Только в сочетании",
    ),
}


def fix_runs(run: Callable, folder: Path, resolver=None) -> dict:
    def with_fixes(profile, fixes):
        return run(folder, profile=profile, fixes=fixes, resolver=resolver)

    runs = {
        rule: with_fixes("legacy", frozenset({rule, BASE[rule]} - {"legacy"})) for rule in FIXES
    }
    runs["legacy"] = with_fixes("legacy", frozenset())
    runs["corrected"] = with_fixes("corrected", frozenset(FIXES))
    return runs


def _values(cell):
    return None if cell is None else tuple(getattr(cell, name) for name in VALUES)


def _order(key):
    return key.period, key.brand, key.media, key.kw


def changed_keys(before, after) -> list:
    old = {c.key: c for c in before}
    new = {c.key: c for c in after}
    keys = old.keys() | new.keys()
    return sorted((k for k in keys if _values(old.get(k)) != _values(new.get(k))), key=_order)


def _weight(hit: tuple) -> tuple:
    key, before, after, _ = hit
    moved = sum(
        abs((getattr(after, part, None) or 0) - (getattr(before, part, None) or 0))
        for part in AMOUNTS
    )
    same_status = getattr(before, "status", None) == getattr(after, "status", None)
    return same_status, -moved, _order(key)


def _entry(rule: str, hits: list) -> dict:
    kind, title_de, title_en, title_ru = NAMES[rule]
    example = None
    if hits:
        key, before, after, _ = min(hits, key=_weight)
        example = {
            "key": key.to_dict(),
            "before": before and before.to_dict(),
            "after": after and after.to_dict(),
        }
    statuses = sum(
        getattr(before, "status", None) != getattr(after, "status", None)
        for _, before, after, _ in hits
    )
    entry = {
        "rule": rule,
        "kind": kind,
        "requires": [base for base in (BASE.get(rule),) if base in FIXES],
        "title_de": title_de,
        "title_en": title_en,
        "title_ru": title_ru,
        "cells_changed": len(hits),
        "status_changed": statuses,
        "example": example,
        "cells": [{"key": key.to_dict(), "rules": rules} for key, _, _, rules in hits],
    }
    if rule in SHARED:
        entry["rules"] = sorted({r for *_, rules in hits for r in rules})
    return entry


def _bucket(causes: list[str], alone: dict, after) -> str:
    if len(causes) > 1:
        return "overlap"
    if causes and _values(alone[causes[0]]) == _values(after):
        return causes[0]
    return "combined"


def _attribute(period: str, runs: dict) -> tuple[dict[str, list], dict]:
    cells = {name: {c.key: c for c in result.cells} for name, result in runs.items()}
    single = {rule: set(changed_keys(runs[BASE[rule]].cells, runs[rule].cells)) for rule in FIXES}
    buckets = {name: [] for name in (*FIXES, *SHARED)}
    different = changed_keys(runs["legacy"].cells, runs["corrected"].cells)
    for key in different:
        causes = [rule for rule in FIXES if key in single[rule]]
        after = cells["corrected"].get(key)
        bucket = _bucket(causes, {rule: cells[rule].get(key) for rule in causes}, after)
        buckets[bucket].append((key, cells["legacy"].get(key), after, causes or list(FIXES)))
    share = {
        "period": period,
        "alone": {rule: len(single[rule]) for rule in FIXES},
        "only": {rule: len(buckets[rule]) for rule in FIXES},
        **{name: len(buckets[name]) for name in SHARED},
        "total": len(different),
    }
    return buckets, share


def comparison(periods: dict[str, dict], golden: dict[str, dict] | None = None) -> dict:
    """Prove the legacy profile against the macro and attribute every corrected cell."""
    buckets = {name: [] for name in (*FIXES, *SHARED)}
    rows, attribution = [], []
    for period, runs in periods.items():
        found, share = _attribute(period, runs)
        attribution.append(share)
        for name, hits in found.items():
            buckets[name] += hits
        proof = (golden or {}).get(period)
        if proof:
            counts = {name: proof[name] for name in ("cells", "equal", "different")}
            rows.append({"period": period, **counts})
    return {
        "periods": rows,
        "fixes": [_entry(rule, hits) for rule, hits in buckets.items() if rule in FIXES or hits],
        "attribution": attribution,
        "total_changed": sum(share["total"] for share in attribution),
    }
