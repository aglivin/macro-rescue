from pathlib import Path

from macro_rescue.brands import Resolver
from macro_rescue.brands.evaluate import labelled
from macro_rescue.contracts import CellKey, RunResult
from macro_rescue.engine import MISTAKES, run
from macro_rescue.engine.cells import evaluate
from macro_rescue.engine.collect import ONLINE, Collector, Row
from macro_rescue.engine.load import load
from macro_rescue.engine.weeks import iso_week, quarter


class TrueBrands(Collector):
    """Collect with the brand of the generator instead of any recognition."""

    def __init__(self, folder: Path):
        inputs = load(folder)
        super().__init__(inputs, quarter(inputs.period), MISTAKES, strict=True)
        texts, truth = labelled(folder)
        self.brands = {
            source: label["Marke"] for (source, _), label in zip(texts, truth, strict=True)
        }

    def _matched(self, spots: list[tuple[Row, str]], resolver: Resolver | None) -> list[str]:
        return [self.brands[row.source] for row, _ in spots]


def _true_status(truth: TrueBrands) -> dict[CellKey, str]:
    period = truth.inputs.period
    cells = (
        evaluate(CellKey(period, *place), slot, MISTAKES) for place, slot in truth.slots.items()
    )
    return {cell.key: cell.status for cell in cells}


def _misread(truth: TrueBrands, corrected: RunResult) -> dict[CellKey, list[dict]]:
    """Name the texts with a wrong brand for every cell they touch."""
    rows = {row.source: row for row in (*truth.inputs.tracking, *truth.inputs.creatives)}
    found: dict[CellKey, list[dict]] = {}
    for match in corrected.matches:
        true, seen = truth.brands[match.source] or None, match.brand
        if true == seen:
            continue
        row = rows[match.source]
        medium = row.values.get("Mediengattung", ONLINE)
        text = {
            "file": match.source.file,
            "row": match.source.row,
            "text": match.text,
            "truth": true,
            "found": seen,
            "method": match.method,
            "reason": match.reason,
        }
        for brand in filter(None, (true, seen)):
            key = CellKey(corrected.period, brand, medium, iso_week(row.day()))
            found.setdefault(key, []).append(text)
    return found


def status_quality(folder: Path, resolver: Resolver | None = None) -> dict:
    """Count the cells whose status differs from the status with the true brand of every text.

    The reference uses the same rules and tolerances as the new engine.
    It does not test whether those rules are right.
    """
    truth = TrueBrands(folder).run(None)
    expected = _true_status(truth)
    macro = {cell.key: cell.status for cell in run(folder, profile="legacy").cells}
    result = run(folder, resolver=resolver)
    corrected = {cell.key: cell.status for cell in result.cells}
    misread = _misread(truth, result)
    wrong = [key for key, status in expected.items() if corrected[key] != status]
    return {
        "cells": len(expected),
        "macro_wrong": sum(macro[key] != status for key, status in expected.items()),
        "corrected_wrong": len(wrong),
        "corrected_wrong_examples": [
            {
                "key": key.to_dict(),
                "truth": expected[key],
                "macro": macro[key],
                "corrected": corrected[key],
                "texts": misread.get(key, []),
            }
            for key in wrong
        ],
    }
