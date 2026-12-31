import argparse
import json
import shutil
import sys
import zipfile
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_PARTS = (
    "__init__.py",
    "contracts.py",
    "errors.py",
    "engine/**/*",
    "brands/**/*",
    "report/__init__.py",
    "report/excel.py",
    "report/style.py",
)
PACKAGE_REQUIRED = ("contracts.py", "errors.py", "engine/__init__.py", "report/excel.py")
PACKAGE_SUFFIXES = {".py", ".yaml", ".yml"}
PACKAGE_EXCLUDED = {"brands/llm.py", "brands/evaluate.py"}
VENDOR = ("openpyxl", "et_xmlfile")
INPUTS = (
    "mediaplan.xlsx",
    "auftraege.csv",
    "werbetracking.csv",
    "agentur_report.xlsx",
    "online_sujets.csv",
)
REPORT_COLUMNS = {"brand": "Marke", "kw": "KW", "media": "Mediengattung", "net": "Netto"}
ZIP_TIME = (2026, 1, 1, 0, 0, 0)


class BuildError(Exception):
    pass


def package_files(source: Path) -> list[Path]:
    missing = [name for name in PACKAGE_REQUIRED if not (source / name).is_file()]
    if missing:
        raise BuildError(f"{source}: missing {', '.join(missing)}")
    found = {
        path.relative_to(source)
        for pattern in PACKAGE_PARTS
        for path in source.glob(pattern)
        if path.is_file() and path.suffix in PACKAGE_SUFFIXES
    }
    return sorted(path for path in found if path.as_posix() not in PACKAGE_EXCLUDED)


def copy_package(source: Path, target: Path) -> list[str]:
    names = []
    for path in package_files(source):
        name = Path("macro_rescue") / path
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / path, target / name)
        names.append(name.as_posix())
    return names


def pack_vendor(name: str, target: Path) -> str:
    try:
        package = distribution(name)
    except PackageNotFoundError as error:
        raise BuildError(f"package {name} is not installed") from error
    archive = target / f"{name}-{package.version}.zip"
    files = [
        item
        for item in package.files or []
        if ".." not in item.parts and "__pycache__" not in item.parts
    ]
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for item in sorted(files, key=str):
            info = zipfile.ZipInfo(item.as_posix(), ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, Path(item.locate()).read_bytes())
    return archive.name


def report_rows(path: Path) -> list[dict]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    rows = workbook["Report"].iter_rows(values_only=True)
    header = list(next(rows))
    absent = [column for column in REPORT_COLUMNS.values() if column not in header]
    if absent:
        raise BuildError(f"{path}: missing column {', '.join(absent)}")
    places = {name: header.index(column) for name, column in REPORT_COLUMNS.items()}
    result = [
        {"row": number, **{name: row[place] for name, place in places.items()}}
        for number, row in enumerate(rows, start=2)
        if row[places["brand"]]
    ]
    workbook.close()
    return result


def copy_period(source: Path, target: Path) -> dict:
    missing = [name for name in INPUTS if not (source / name).is_file()]
    if missing:
        raise BuildError(f"{source}: missing {', '.join(missing)}")
    target.mkdir(parents=True)
    for name in INPUTS:
        shutil.copyfile(source / name, target / name)
    return {"files": list(INPUTS), "report_rows": report_rows(source / "agentur_report.xlsx")}


def build(source: Path, data: Path, target: Path) -> dict:
    package_files(source)
    periods = sorted(path for path in data.glob("[0-9][0-9][0-9][0-9]-Q[1-4]") if path.is_dir())
    if not periods:
        raise BuildError(f"{data}: no quarter folder found")
    shutil.rmtree(target, ignore_errors=True)
    (target / "vendor").mkdir(parents=True)
    manifest = {
        "package": copy_package(source, target / "package"),
        "vendor": [f"vendor/{pack_vendor(name, target / 'vendor')}" for name in VENDOR],
        "periods": {path.name: copy_period(path, target / "data" / path.name) for path in periods},
    }
    text = json.dumps(manifest, ensure_ascii=False, indent=1, default=str)
    (target / "manifest.json").write_text(text + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=ROOT / "src" / "macro_rescue")
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--target", type=Path, default=ROOT / "site" / "py")
    options = parser.parse_args()
    try:
        manifest = build(options.source, options.data, options.target)
    except BuildError as error:
        print(f"build_site: {error}", file=sys.stderr)
        return 1
    print(f"{len(manifest['package'])} package files, {len(manifest['periods'])} quarters")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
