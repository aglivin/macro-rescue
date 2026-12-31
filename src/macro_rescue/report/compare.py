from collections.abc import Callable
from pathlib import Path

FIXES = ("R01", "R03", "R08", "R11")
AMOUNTS = ("plan", "order", "agency", "tracking")
VALUES = (*AMOUNTS, "status")
SHARED = ("overlap", "combined")


def fix_runs(run: Callable, folder: Path, resolver=None) -> dict:
    def with_fixes(profile, fixes):
        return run(folder, profile=profile, fixes=fixes, resolver=resolver)

    runs = {rule: with_fixes("legacy", frozenset({rule})) for rule in FIXES}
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
        "cells_changed": len(hits),
        "status_changed": statuses,
        "example": example,
        "cells": [{"key": key.to_dict(), "rules": rules} for key, _, _, rules in hits],
    }
    if rule in SHARED:
        entry["rules"] = sorted({r for *_, rules in hits for r in rules})
    return entry


def comparison(periods: dict[str, dict], golden: dict[str, dict] | None = None) -> dict:
    """Prove the legacy profile against the macro and attribute every corrected cell."""
    buckets = {name: [] for name in (*FIXES, *SHARED)}
    rows = []
    total = 0
    for period, runs in periods.items():
        legacy = {c.key: c for c in runs["legacy"].cells}
        corrected = {c.key: c for c in runs["corrected"].cells}
        different = changed_keys(runs["legacy"].cells, runs["corrected"].cells)
        single = {rule: set(changed_keys(runs["legacy"].cells, runs[rule].cells)) for rule in FIXES}
        for key in different:
            causes = [rule for rule in FIXES if key in single[rule]]
            bucket = causes[0] if len(causes) == 1 else "overlap" if causes else "combined"
            after = corrected.get(key)
            if len(causes) == 1:
                after = {c.key: c for c in runs[bucket].cells}.get(key)
            buckets[bucket].append((key, legacy.get(key), after, causes or list(FIXES)))
        total += len(different)
        proof = (golden or {}).get(period)
        if proof:
            counts = {name: proof[name] for name in ("cells", "equal", "different")}
            rows.append({"period": period, **counts})
    fixes = [_entry(rule, hits) for rule, hits in buckets.items() if rule in FIXES or hits]
    return {"periods": rows, "fixes": fixes, "total_changed": total}
