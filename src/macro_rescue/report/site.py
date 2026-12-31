import json
from pathlib import Path

from macro_rescue.report import compare, pipeline

TOKEN_KEYS = {
    "tokens_in": ("input", "in", "input_tokens", "prompt_tokens"),
    "tokens_out": ("output", "out", "output_tokens", "completion_tokens"),
}


def llm_usage(recordings: Path) -> dict:
    records = [
        json.loads(path.read_text(encoding="utf-8")) for path in sorted(recordings.glob("*.json"))
    ]
    usage = {
        "model": ", ".join(sorted({r["model"] for r in records})) or None,
        "recorded_on": max((r["date"] for r in records), default=None),
        "llm_calls": len(records),
    }
    for field, names in TOKEN_KEYS.items():
        usage[field] = sum(_tokens(record, field, names) for record in records)
    return usage


def _tokens(record: dict, field: str, names: tuple[str, ...]) -> int:
    tokens = record.get("tokens")
    if isinstance(tokens, dict):
        return next((tokens[name] for name in names if name in tokens), 0)
    return record.get(field, 0)


def _write(target: Path, name: str, data) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=1)
    (target / name).write_text(text + "\n", encoding="utf-8")


def export(target: Path, root: Path = Path(), llm: str = "auto") -> None:
    folders = sorted(p for p in (root / "data").iterdir() if p.is_dir())
    if not folders:
        raise FileNotFoundError(f"Keine Quartale in {root / 'data'}")
    llm_client = pipeline.client(llm, root / "recordings")
    resolver = pipeline.resolver(llm_client)
    engine = pipeline.part("engine")
    runs = {f.name: compare.fix_runs(engine.run, f, resolver) for f in folders}
    workbook = pipeline.part("reader").extract(root / pipeline.WORKBOOK)
    legacy = workbook.to_dict()
    rules = [] if llm_client is None else pipeline.part("reader").catalogue(workbook, llm_client)
    brands = pipeline.part("brands.evaluation").evaluate(folders[-1], resolver=resolver)
    corrected = {period: r["corrected"] for period, r in runs.items()}
    files = {
        "legacy.json": {key: legacy[key] for key in ("file", "modules", "sheets", "calls")},
        "rules.json": [rule.to_dict() for rule in rules],
        "comparison.json": compare.comparison(runs),
        "cells.json": {
            period: {
                profile: [c.to_dict() for c in r[profile].cells]
                for profile in ("legacy", "corrected")
            }
            for period, r in runs.items()
        },
        "findings.json": {p: [f.to_dict() for f in r.findings] for p, r in corrected.items()},
        "brands.json": brands,
        "run.json": {
            **llm_usage(root / "recordings"),
            "rows_read": {p: r.rows_read for p, r in corrected.items()},
            "seconds": round(sum(r.seconds for r in corrected.values()), 3),
        },
    }
    target.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        _write(target, name, data)
