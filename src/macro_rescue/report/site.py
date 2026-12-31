import json
from pathlib import Path

from macro_rescue.report import compare, pipeline
from macro_rescue.report.sheets import button_cells, workbook_view

COUNTS = ("cells", "macro_wrong", "corrected_wrong")
COMPACT = ("cells.json", "legacy.json")


def llm_usage(records: list[dict]) -> dict:
    return {
        "model": ", ".join(sorted({r["model"] for r in records})) or None,
        "recorded_on": max((r["recorded_on"] for r in records), default=None),
        "llm_calls": len(records),
        "tokens_in": sum(r["tokens_in"] for r in records),
        "tokens_out": sum(r["tokens_out"] for r in records),
    }


def _legacy(workbook: dict, xlsm: Path) -> dict:
    view = workbook_view(xlsm)
    sheets = [sheet | view[sheet["name"]] for sheet in workbook["sheets"]]
    places = button_cells(xlsm)
    buttons = [button | places.get(button["macro"], {}) for button in workbook["buttons"]]
    kept = {key: workbook[key] for key in ("file", "modules", "calls")}
    return kept | {"sheets": sheets, "buttons": buttons}


def _english_notes(root: Path) -> dict[str, str]:
    review = pipeline.part("reader").load_review(root / pipeline.REVIEW)
    return {entry["id"]: entry.get("note_en", "") for entry in review.rules}


def _rule(entry, note_en: str) -> dict:
    review = {"proposals": list(entry.proposals), "model_kind": entry.model_kind}
    titles = {"model_title_de": entry.model_title_de, "model_title_en": entry.model_title_en}
    return entry.rule.to_dict() | review | titles | {"note": entry.note, "note_en": note_en}


def _listed(example: dict) -> bool:
    texts = example["texts"]
    in_review = bool(texts) and all(text["method"] == "review" for text in texts)
    return in_review and example["corrected"] == "pruefen"


def _quality(found: dict[str, dict]) -> dict:
    periods = {
        period: {name: quality[name] for name in COUNTS}
        | {"on_review_list": sum(map(_listed, quality["corrected_wrong_examples"]))}
        for period, quality in found.items()
    }
    names = (*COUNTS, "on_review_list")
    totals = {name: sum(row[name] for row in periods.values()) for name in names}
    return totals | {"periods": periods}


def _run(corrected: dict, records: list[dict]) -> dict:
    return {
        **llm_usage(records),
        "rows_read": {period: result.rows_read for period, result in corrected.items()},
        "skipped": {period: len(result.skipped) for period, result in corrected.items()},
        "seconds": {period: round(result.seconds, 3) for period, result in corrected.items()},
    }


def _write(target: Path, name: str, data) -> None:
    layout = {"separators": (",", ":")} if name in COMPACT else {"indent": 1}
    text = json.dumps(data, ensure_ascii=False, **layout)
    (target / name).write_text(text + "\n", encoding="utf-8")


def export(target: Path, root: Path = Path(), llm: str = "recorded") -> None:
    folders = sorted(p for p in (root / "data").iterdir() if p.is_dir())
    if not folders:
        raise FileNotFoundError(f"Keine Quartale in {root / 'data'}")
    llm_client = pipeline.client(llm, root / "recordings")
    resolver = pipeline.resolver(llm_client)
    engine = pipeline.part("engine")
    runs = {f.name: compare.fix_runs(engine.run, f, resolver) for f in folders}
    golden = {period: pipeline.proof(found["legacy"], root) for period, found in runs.items()}
    unproven = [period for period, proof in golden.items() if proof is None]
    if unproven:
        raise FileNotFoundError(f"Ergebnis des Makros fehlt: {', '.join(unproven)}")
    xlsm = root / pipeline.WORKBOOK
    rules = pipeline.reviewed(root, llm_client)
    notes = _english_notes(root)
    brands = pipeline.part("brands.evaluate").evaluate(folders[-1], resolver=resolver)
    measure = pipeline.part("report.quality").status_quality
    quality = {folder.name: measure(folder, resolver) for folder in folders}
    corrected = {period: found["corrected"] for period, found in runs.items()}
    files = {
        "legacy.json": _legacy(pipeline.part("reader").extract(xlsm).to_dict(), xlsm),
        "rules.json": [_rule(entry, notes.get(entry.rule.id, "")) for entry in rules],
        "comparison.json": compare.comparison(runs, golden),
        "cells.json": {
            period: {
                profile: [c.to_dict() for c in found[profile].cells]
                for profile in ("legacy", "corrected")
            }
            for period, found in runs.items()
        },
        "findings.json": {p: [f.to_dict() for f in r.findings] for p, r in corrected.items()},
        "brands.json": brands | {"period": folders[-1].name},
        "quality.json": _quality(quality),
        "run.json": _run(corrected, list(getattr(llm_client, "used", {}).values())),
    }
    target.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        _write(target, name, data)
