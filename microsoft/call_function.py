import argparse
import base64
import json
import os
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from macro_rescue.report.pipeline import INPUT_FILES

URL_SETTING = "MACRO_RESCUE_FUNCTION_URL"
KEY_SETTING = "MACRO_RESCUE_FUNCTION_KEY"
TIMEOUT_SECONDS = 230


class CallError(Exception):
    pass


def setting(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise CallError(f"Die Einstellung {name} fehlt.")
    return value


def payload(folder: Path, profile: str) -> bytes:
    missing = [name for name in INPUT_FILES if not (folder / name).is_file()]
    if missing:
        raise CallError(f"Es fehlen Dateien: {', '.join(missing)}.")
    files = [
        {
            "name": name,
            "content_base64": base64.b64encode((folder / name).read_bytes()).decode("ascii"),
        }
        for name in INPUT_FILES
    ]
    return json.dumps({"period": folder.name, "profile": profile, "files": files}).encode()


def send(body: bytes) -> dict:
    request = Request(
        f"{setting(URL_SETTING).rstrip('/')}/api/reconcile",
        data=body,
        headers={"Content-Type": "application/json", "x-functions-key": setting(KEY_SETTING)},
        method="POST",
    )
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except HTTPError as error:
        raise CallError(f"Status {error.code}: {error_message(error)}") from error
    except (URLError, TimeoutError) as error:
        raise CallError("Der Prüfdienst ist nicht erreichbar.") from error


def error_message(error: HTTPError) -> str:
    try:
        return json.loads(error.read())["error"]["message"]
    except (ValueError, KeyError, TypeError):
        return "Der Prüfdienst hat den Aufruf abgelehnt."


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send one quarter to the Azure Function.")
    parser.add_argument("folder", type=Path, help="Quarter folder, for example data/2026-Q4.")
    parser.add_argument("--out", type=Path, default=Path("outbox"))
    parser.add_argument("--profile", choices=("corrected", "legacy"), default="corrected")
    args = parser.parse_args(arguments)
    try:
        started = time.perf_counter()
        answer = send(payload(args.folder.resolve(), args.profile))
        seconds = time.perf_counter() - started
    except CallError as error:
        print(error, file=sys.stderr)
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    report = args.out / Path(answer["report_name"]).name
    report.write_bytes(base64.b64decode(answer["report_base64"]))
    model = "mit Modell" if answer["model_used"] else "ohne Modell"
    print(f"{answer['finding_count']} Auffälligkeiten in {seconds:.1f} Sekunden, {model}.")
    print(f"Bericht: {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
