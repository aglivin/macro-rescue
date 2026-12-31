import argparse
import json
import uuid
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ICONS = ("color.png", "outline.png")


def https_url(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname:
        raise argparse.ArgumentTypeError("must be an https URL")
    return value.rstrip("/")


def function_url(value: str) -> str:
    url = https_url(value).removesuffix("/api")
    parts = urlsplit(url)
    if parts.path or parts.query or parts.fragment:
        raise argparse.ArgumentTypeError("must be the address of the function app without a path")
    return url


def render(app_id: str, reports_url: str, function_url: str, auth_id: str) -> dict[str, str]:
    manifest = _load("manifest.json")
    manifest["id"] = str(uuid.UUID(app_id))
    agent = _load("declarativeAgent.json")
    agent["instructions"] = (HERE / agent["instructions"]).read_text(encoding="utf-8")
    agent["capabilities"][0]["items_by_url"][0]["url"] = reports_url
    plugin = _load("plugin.json")
    plugin["runtimes"][0]["auth"]["reference_id"] = auth_id
    openapi = (HERE / "openapi.yaml").read_text(encoding="utf-8")
    files = {
        "manifest.json": _dump(manifest),
        "declarativeAgent.json": _dump(agent),
        "plugin.json": _dump(plugin),
        "openapi.yaml": openapi.replace("https://REPLACE_FUNCTION.azurewebsites.net", function_url),
    }
    unfinished = [name for name, text in files.items() if "REPLACE_" in text]
    if unfinished:
        raise ValueError(f"Placeholders left in: {', '.join(unfinished)}")
    return files


def write(files: dict[str, str], target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in files.items():
            archive.writestr(name, text)
        for icon in ICONS:
            archive.write(HERE / icon, icon)


def _load(name: str) -> dict:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def _dump(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Microsoft 365 app package.")
    parser.add_argument("--app-id", default=str(uuid.uuid4()))
    parser.add_argument("--reports-url", required=True, type=https_url)
    parser.add_argument("--function-url", required=True, type=function_url)
    parser.add_argument("--auth-id", required=True)
    parser.add_argument("--out", type=Path, default=Path("dist") / "werbecontrolling-agent.zip")
    args = parser.parse_args()
    write(render(args.app_id, args.reports_url, args.function_url, args.auth_id), args.out)
    print(args.out)


if __name__ == "__main__":
    main()
