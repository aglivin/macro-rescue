"""Run the macro reader with the real model and publish the score of the last run."""

import argparse
import json
import shutil
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from macro_rescue.reader import build_catalogue, extract, load_truth, score

ROOT = Path(__file__).parents[1]
SCORE = ROOT / "docs" / "reader-score.json"
QUOTA_PAUSE_SECONDS = 60
COUNTS = ("found", "wrong_kind", "missed", "rejected", "false_alarms", "proposals", "technical")


@dataclass(frozen=True)
class Case:
    name: str
    workbook: Path
    truth: Path
    recordings: Path


CASES = (
    Case(
        "Werbecontrolling",
        ROOT / "legacy" / "Werbecontrolling_v7_final_NEU.xlsm",
        ROOT / "legacy" / "TRUTH.yaml",
        ROOT / "recordings",
    ),
    Case(
        "Reisekosten",
        ROOT / "tests" / "reader" / "fixtures" / "reisekosten.xlsm",
        ROOT / "tests" / "reader" / "fixtures" / "reise_truth.yaml",
        ROOT / "recordings" / "reisekosten",
    ),
)


def measure(case: Case, client) -> dict:
    workbook = extract(case.workbook)
    truths = load_truth(case.truth)
    report = build_catalogue(workbook, client)
    result = score(report.rules, truths, workbook)
    raised = {rule.id for rule in report.rules if rule.kind in ("mistake", "question")}
    return {
        "rules_in_truth": len(truths),
        "found": list(result.found),
        "wrong_kind": list(result.wrong_kind),
        "missed": list(result.missed),
        "rejected": len(report.rejected),
        "false_alarms": len(raised & set(result.extra)),
        "proposals": len(report.proposals),
        "technical": len(report.technical),
        "explained": report.coverage.explained,
        "places": report.coverage.total,
    }


def usage(folder: Path) -> dict:
    records = [json.loads(p.read_text("utf-8")) for p in sorted(folder.glob("rule_*.json"))]
    return {
        "calls": len(records),
        "tokens_in": sum(record["tokens_in"] for record in records),
        "tokens_out": sum(record["tokens_out"] for record in records),
        "model": ", ".join(sorted({record["model"] for record in records})),
    }


class ResumingClient:
    def __init__(self, live, folder: Path):
        from macro_rescue.llm import RecordedClient, RecordingClient

        self.recorded = RecordedClient(folder, live.model)
        self.recording = RecordingClient(live, folder)
        self.replayed = 0

    def ask(self, task, prompt, schema):
        from macro_rescue.llm import MissingRecording

        try:
            answer = self.recorded.ask(task, prompt, schema)
        except MissingRecording:
            return self.recording.ask(task, prompt, schema)
        self.replayed += 1
        return answer


def live_run(case: Case, folder: Path) -> dict:
    from macro_rescue.llm import AzureClient

    summary = folder / "summary.json"
    if summary.is_file():
        return json.loads(summary.read_text("utf-8"))
    time.sleep(QUOTA_PAUSE_SECONDS)
    started = time.monotonic()
    client = ResumingClient(AzureClient(), folder)
    measured = measure(case, client)
    seconds = round(time.monotonic() - started, 1)
    result = {
        "date": datetime.now(UTC).date().isoformat(),
        **measured,
        **usage(folder),
        "replayed_calls": client.replayed,
        "seconds": None if client.replayed else seconds,
    }
    summary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return result


def spread(runs: list[dict]) -> dict:
    values = {
        name: [run[name] if isinstance(run[name], int) else len(run[name]) for run in runs]
        for name in COUNTS
    }
    return {name: {"min": min(v), "max": max(v)} for name, v in values.items()}


def publish(case: Case, folder: Path) -> None:
    case.recordings.mkdir(parents=True, exist_ok=True)
    for old in case.recordings.glob("rule_*.json"):
        old.unlink()
    for new in folder.glob("rule_*.json"):
        shutil.copy(new, case.recordings / new.name)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="folder for the recordings of every run")
    parser.add_argument("--runs", type=int, default=3)
    options = parser.parse_args()
    results = {}
    for case in CASES:
        folders = [options.work / f"run-{n}" / case.name for n in range(1, options.runs + 1)]
        runs = [live_run(case, folder) for folder in folders]
        publish(case, folders[-1])
        results[case.name] = {"last_run": runs[-1], "runs": len(runs), "spread": spread(runs)}
    SCORE.parent.mkdir(exist_ok=True)
    SCORE.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()
