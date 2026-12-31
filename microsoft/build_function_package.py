import argparse
import json
import zipfile
from dataclasses import fields
from pathlib import Path

from macro_rescue.contracts import Rule

ROOT = Path(__file__).resolve().parents[1]
FUNCTION_FILES = ("function_app.py", "service.py", "host.json", "requirements.txt")
READABLE_FILE = 0o100644


def build(root: Path, target: Path) -> list[str]:
    function = root / "microsoft" / "function"
    package = root / "src" / "macro_rescue"
    entries = {name: function / name for name in FUNCTION_FILES}
    rules = root / "site" / "data" / "rules.json"
    for path in sorted(package.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            entries[f"macro_rescue/{path.relative_to(package).as_posix()}"] = path
    missing = [
        name for name, path in {**entries, "rules.json": rules}.items() if not path.is_file()
    ]
    if missing:
        raise SystemExit(f"Missing files, run the site export first: {', '.join(missing)}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, path in entries.items():
            add(archive, name, path.read_bytes())
        add(archive, "rules.json", contract_rules(rules.read_text(encoding="utf-8")).encode())
    return [*entries, "rules.json"]


def add(archive: zipfile.ZipFile, name: str, content: bytes) -> None:
    entry = zipfile.ZipInfo(name)
    entry.external_attr = READABLE_FILE << 16
    entry.compress_type = zipfile.ZIP_DEFLATED
    archive.writestr(entry, content)


def contract_rules(text: str) -> str:
    names = [field.name for field in fields(Rule)]
    rules = [Rule(**{name: item[name] for name in names}) for item in json.loads(text)]
    return json.dumps([rule.to_dict() for rule in rules], ensure_ascii=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the zip for the Azure Function.")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "function.zip")
    args = parser.parse_args()
    print(f"{args.out}: {len(build(ROOT, args.out))} files")


if __name__ == "__main__":
    main()
