from importlib import import_module
from pathlib import Path

from macro_rescue.report.temporary_rules import temporary_rules_from_truth

INPUT_FILES = (
    "mediaplan.xlsx",
    "auftraege.csv",
    "werbetracking.csv",
    "agentur_report.xlsx",
    "online_sujets.csv",
)
WORKBOOK = Path("legacy") / "Werbecontrolling_v7_final_NEU.xlsm"
RECORDINGS = Path("recordings")
GOLDEN = Path("legacy") / "golden"


def part(name: str):
    return import_module(f"macro_rescue.{name}")


def client(mode: str, recordings: Path = RECORDINGS):
    if mode == "off" or (mode == "auto" and not recordings.is_dir()):
        return None
    if mode == "azure":
        return part("llm").AzureClient()
    return part("llm").RecordedClient(recordings)


def resolver(llm_client):
    return None if llm_client is None else part("brands.llm").make_resolver(llm_client)


def check_inputs(folder: Path) -> None:
    missing = [name for name in INPUT_FILES if not (folder / name).is_file()]
    if missing:
        raise FileNotFoundError(f"In {folder} fehlen: {', '.join(missing)}")


class ForgivingClient:
    """Lets an unknown text go to review when nobody recorded an answer for it."""

    def __init__(self, recorded):
        self.recorded = recorded

    def ask(self, task, prompt, schema):
        llm = part("llm")
        try:
            return self.recorded.ask(task, prompt, schema)
        except llm.MissingRecording as error:
            raise llm.LlmUnavailable(str(error)) from error


def run(folder: Path, profile: str = "corrected", llm: str = "auto"):
    check_inputs(folder)
    llm_client = client(llm)
    if llm == "auto" and llm_client:
        llm_client = ForgivingClient(llm_client)
    return part("engine").run(folder, profile=profile, resolver=resolver(llm_client))


def proof(legacy_result, root: Path = Path()) -> dict | None:
    golden = root / GOLDEN / f"{legacy_result.period}.csv"
    return part("engine").compare_with_golden(legacy_result, golden) if golden.is_file() else None


def read_rules(xlsm: Path, llm_client) -> list:
    reader = part("reader")
    return reader.catalogue(reader.extract(xlsm), llm_client)


def _temporary(root: Path, llm_client) -> list:
    return temporary_rules_from_truth(root / "legacy" / "TRUTH.yaml")


def _reviewed(root: Path, llm_client) -> list:
    reader = part("reader")
    workbook = reader.extract(root / WORKBOOK)
    review = reader.load_review(root / "legacy" / "review.yaml")
    return reader.final_rules(workbook, reader.build_catalogue(workbook, llm_client), review)


RULES = _temporary


def optional_rules(llm: str = "auto") -> tuple[list, str | None]:
    try:
        llm_client = client("recorded" if llm == "off" else llm)
        if not WORKBOOK.is_file() or llm_client is None:
            return [], f"Regelkatalog ausgelassen: {WORKBOOK} oder Aufzeichnungen fehlen."
        return RULES(Path(), llm_client), None
    except Exception as error:
        return [], f"Regelkatalog ausgelassen: {error}"
