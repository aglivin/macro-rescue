from collections.abc import Callable
from pathlib import Path

FIXES = ("R01", "R03", "R08", "R11")
VALUES = ("plan", "order", "agency", "tracking", "status")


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


def _entry(rule: str, hits: list) -> dict:
    example = None
    if hits:
        key, before, after, _ = hits[0]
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
    }
    if rule in ("overlap", "combined"):
        entry["rules"] = sorted({r for *_, rules in hits for r in rules})
    return entry


def comparison(periods: dict[str, dict]) -> dict:
    buckets = {name: [] for name in (*FIXES, "overlap", "combined")}
    rows = []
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
        total = len(legacy.keys() | corrected.keys())
        rows.append(
            {
                "period": period,
                "cells": total,
                "equal": total - len(different),
                "different": len(different),
            }
        )
    fixes = [_entry(rule, hits) for rule, hits in buckets.items() if rule in FIXES or hits]
    return {
        "periods": rows,
        "fixes": fixes,
        "total_changed": sum(row["different"] for row in rows),
    }
