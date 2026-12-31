import argparse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FUNCTION_FILES = ("function_app.py", "service.py", "host.json", "requirements.txt")
READABLE_FILE = 0o100644


def build(root: Path, target: Path) -> list[str]:
    function = root / "microsoft" / "function"
    package = root / "src" / "macro_rescue"
    entries = {name: function / name for name in FUNCTION_FILES}
    entries["rules.json"] = root / "site" / "data" / "rules.json"
    for path in sorted(package.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            entries[f"macro_rescue/{path.relative_to(package).as_posix()}"] = path
    missing = [name for name, path in entries.items() if not path.is_file()]
    if missing:
        raise SystemExit(f"Missing files, run the site export first: {', '.join(missing)}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, path in entries.items():
            add(archive, name, path.read_bytes())
    return list(entries)


def add(archive: zipfile.ZipFile, name: str, content: bytes) -> None:
    entry = zipfile.ZipInfo(name)
    entry.external_attr = READABLE_FILE << 16
    entry.compress_type = zipfile.ZIP_DEFLATED
    archive.writestr(entry, content)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the zip for the Azure Function.")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "function.zip")
    args = parser.parse_args()
    print(f"{args.out}: {len(build(ROOT, args.out))} files")


if __name__ == "__main__":
    main()
