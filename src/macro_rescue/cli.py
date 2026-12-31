import json
import time
from contextlib import contextmanager
from enum import StrEnum
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Annotated

import typer

from macro_rescue.llm import LlmUnavailable, RecordingFailed
from macro_rescue.report import compare as fixes
from macro_rescue.report import excel, pipeline, site
from macro_rescue.report.watch import Watcher

app = typer.Typer(no_args_is_help=True)


class Profile(StrEnum):
    corrected = "corrected"
    legacy = "legacy"


class Recorded(StrEnum):
    all = "all"
    rules = "rules"
    brands = "brands"


class Llm(StrEnum):
    auto = "auto"
    off = "off"
    recorded = "recorded"
    azure = "azure"


Quarter = Annotated[Path, typer.Argument(help="Folder with the five input files of a quarter.")]
Workbook = Annotated[Path, typer.Argument(help="Workbook with the VBA macro.")]
LlmOption = Annotated[Llm, typer.Option("--llm", help="auto uses recordings if the folder exists.")]


@contextmanager
def german_errors():
    try:
        yield
    except (LlmUnavailable, RecordingFailed) as error:
        typer.echo(f"Fehler: Das Modell hat keine brauchbare Antwort gegeben ({error}).")
        raise typer.Exit(1) from None
    except Exception as error:
        typer.echo(f"Fehler: {error}")
        raise typer.Exit(1) from None


def known_rules() -> list:
    rules, note = pipeline.optional_rules()
    if note:
        typer.echo(note)
    return rules


def build_report(folder: Path, path: Path, profile: str, llm: str, rules: list) -> str:
    result = pipeline.run(folder, profile, llm)
    excel.write(result, rules, path)
    review = sum(m.method == "review" for m in result.matches)
    high = sum(f.severity == "hoch" for f in result.findings)
    return f"{len(result.findings)} Auffälligkeiten ({high} hoch), {review} Markentexte zu prüfen."


@app.callback()
def main() -> None:
    """Read, prove and replace a VBA workbook."""


@app.command()
def version() -> None:
    """Print the installed version."""
    typer.echo(package_version("macro-rescue"))


@app.command("read-macro")
def read_macro(
    workbook: Workbook = pipeline.WORKBOOK,
    out: Annotated[Path, typer.Option(help="Rule catalogue as JSON.")] = Path("rules.json"),
    llm: LlmOption = Llm.auto,
) -> None:
    """Read the VBA code and write the rule catalogue."""
    with german_errors():
        client = pipeline.client("recorded" if llm == Llm.auto else llm)
        if client is None:
            raise ValueError("Der Regelkatalog braucht --llm recorded oder azure.")
        rules = pipeline.read_rules(workbook, client)
        out.parent.mkdir(parents=True, exist_ok=True)
        data = [rule.to_dict() for rule in rules]
        out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        for rule in rules:
            typer.echo(f"{rule.id}  {rule.module}:{rule.line_from}  {rule.title_de}")
        typer.echo(f"{len(rules)} Regeln gespeichert: {out}")


@app.command()
def run(
    folder: Quarter,
    out: Annotated[Path | None, typer.Option(help="Excel report to write.")] = None,
    profile: Annotated[Profile, typer.Option(help="Rule set.")] = Profile.corrected,
    llm: LlmOption = Llm.auto,
) -> None:
    """Check one quarter and write the Excel report."""
    with german_errors():
        path = out or Path("outbox") / f"Werbecontrolling_{folder.resolve().name}.xlsx"
        typer.echo(build_report(folder, path, profile, llm, known_rules()))
        typer.echo(f"Bericht: {path}")


@app.command()
def compare(
    folders: Annotated[list[Path], typer.Argument(help="One or more quarter folders.")],
    llm: LlmOption = Llm.auto,
) -> None:
    """Prove the engine against the macro and show what the corrected rules change."""
    with german_errors():
        resolver = pipeline.resolver(pipeline.client(llm))
        engine = pipeline.part("engine")
        for folder in folders:
            pipeline.check_inputs(folder)
        runs = {}
        for folder in folders:
            found = fixes.fix_runs(engine.run, folder, resolver)
            runs[found["legacy"].period] = found
        golden = {period: pipeline.proof(found["legacy"]) for period, found in runs.items()}
        summary = fixes.comparison(runs, golden)
        for row in summary["periods"]:
            typer.echo(
                f"{row['period']}: {row['equal']} von {row['cells']} Zellen gleich mit dem Makro, "
                f"{row['different']} anders"
            )
        for period in (name for name, proof in golden.items() if proof is None):
            typer.echo(f"{period}: kein gespeichertes Ergebnis des Makros vorhanden")
        typer.echo("Änderungen:")
        for entry in summary["fixes"]:
            shared = entry["kind"] == "shared"
            name = entry["title_de"] if shared else f"{entry['rule']} {entry['title_de']}"
            typer.echo(
                f"  {name}: {entry['cells_changed']} Zellen, "
                f"{entry['status_changed']} mit neuem Status"
            )
        typer.echo(f"Summe: {summary['total_changed']} Zellen")


@app.command()
def evaluate(folder: Quarter, llm: LlmOption = Llm.auto) -> None:
    """Measure brand recognition against the generator truth."""
    with german_errors():
        pipeline.check_inputs(folder)
        resolver = pipeline.resolver(pipeline.client(llm))
        data = pipeline.part("brands.evaluate").evaluate(folder, resolver=resolver)
        typer.echo("Methode              Präzision  Trefferquote  falsch  verpasst  prüfen")
        for row in data["evaluation"]:
            typer.echo(
                f"{row['method']:<20} {row['precision']:>9.1%} {row['recall']:>13.1%} "
                f"{row['false_hits']:>7} {row['missed']:>9} {row['to_review']:>7}"
            )


@app.command()
def watch(
    inbox: Annotated[Path, typer.Argument(help="Quarter folder, or folder of quarter folders.")],
    out: Annotated[Path, typer.Option(help="Folder for reports and the state file.")] = Path(
        "outbox"
    ),
    once: Annotated[bool, typer.Option("--once", help="Check once and stop.")] = False,
    interval: Annotated[float, typer.Option(help="Seconds between checks.")] = 2.0,
    settle: Annotated[float, typer.Option(help="Seconds a file size must stay the same.")] = 1.0,
    llm: LlmOption = Llm.auto,
) -> None:
    """Wait for the input files and write the report without any click."""
    with german_errors():
        rules = known_rules()
        watcher = Watcher(
            inbox,
            out,
            lambda folder, path: build_report(folder, path, "corrected", llm, rules),
            typer.echo,
        )
    typer.echo(f"Überwache {inbox}. Berichte landen in {out}.")
    try:
        while True:
            with german_errors():
                succeeded = watcher.poll(settle)
            if once:
                raise typer.Exit(0 if succeeded else 1)
            time.sleep(interval)
    except KeyboardInterrupt:
        typer.echo("Beendet.")


@app.command("export-site")
def export_site(
    target: Annotated[Path, typer.Argument(help="Target folder.")] = Path("site/data"),
    llm: LlmOption = Llm.recorded,
) -> None:
    """Write the JSON files of the demo site."""
    with german_errors():
        site.export(target, llm=llm)
        typer.echo(f"Website-Daten geschrieben: {target}")


@app.command()
def record(
    recordings: Annotated[Path, typer.Option(help="Folder for the answers.")] = pipeline.RECORDINGS,
    only: Annotated[Recorded, typer.Option(help="Which questions to ask.")] = Recorded.all,
) -> None:
    """Ask the real model once and store the answers for offline runs."""
    with german_errors():
        llm = pipeline.part("llm")
        client = llm.RecordingClient(llm.AzureClient(), recordings)
        if only != Recorded.brands:
            rules = pipeline.read_rules(pipeline.WORKBOOK, client)
            typer.echo(f"{len(rules)} Regeln aufgezeichnet: {recordings}")
        if only != Recorded.rules:
            folders = sorted(p for p in Path("data").iterdir() if p.is_dir())
            for folder in folders:
                pipeline.part("brands.evaluate").evaluate(
                    folder, resolver=pipeline.resolver(client)
                )
            typer.echo(f"Marken aus {len(folders)} Quartalen aufgezeichnet: {recordings}")
