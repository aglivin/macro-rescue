from importlib import import_module
from pathlib import Path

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


def run(folder: Path, profile: str = "corrected", llm: str = "auto"):
    check_inputs(folder)
    return part("engine").run(folder, profile=profile, resolver=resolver(client(llm)))


def proof(legacy_result, root: Path = Path()) -> dict | None:
    golden = root / GOLDEN / f"{legacy_result.period}.csv"
    return part("engine").compare_with_golden(legacy_result, golden) if golden.is_file() else None


def read_rules(xlsm: Path, llm_client) -> list:
    reader = part("reader")
    return reader.catalogue(reader.extract(xlsm), llm_client)


def optional_rules(llm: str = "auto") -> tuple[list, str | None]:
    try:
        llm_client = client("recorded" if llm == "off" else llm)
        if not WORKBOOK.is_file() or llm_client is None:
            return [], f"Regelkatalog ausgelassen: {WORKBOOK} oder Aufzeichnungen fehlen."
        return read_rules(WORKBOOK, llm_client), None
    except Exception as error:
        return [], f"Regelkatalog ausgelassen: {error}"
