import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from macro_rescue.report.pipeline import INPUT_FILES

MANAGEMENT = "https://management.azure.com"
STORAGE = "https://storage.azure.com"
DEPLOYMENT = "macro-rescue-flow"
POLL_SECONDS = 1


class DemoError(Exception):
    pass


def az(*arguments: str) -> dict:
    try:
        done = subprocess.run(
            ["az", *arguments, "--output", "json"], capture_output=True, text=True, check=True
        )
    except FileNotFoundError as error:
        raise DemoError("Das Programm az (Azure CLI) fehlt.") from error
    except subprocess.CalledProcessError as error:
        raise DemoError("Die Anmeldung fehlt. Bitte az login ausführen.") from error
    return json.loads(done.stdout)


def call(method: str, url: str, token: str, data: bytes | None = None, **headers: str) -> bytes:
    names = {name.replace("_", "-"): value for name, value in headers.items()}
    request = Request(
        url, data=data, method=method, headers={"Authorization": f"Bearer {token}", **names}
    )
    try:
        with urlopen(request, timeout=60) as response:
            return response.read()
    except HTTPError as error:
        raise DemoError(f"Azure hat den Aufruf abgelehnt, Status {error.code}.") from error
    except (URLError, TimeoutError) as error:
        raise DemoError("Azure ist nicht erreichbar.") from error


class Flow:
    def __init__(self, subscription: str, group: str):
        login = self._login(subscription, MANAGEMENT)
        self._management = login["accessToken"]
        self._storage = self._login(subscription, STORAGE)["accessToken"]
        self._group = f"{MANAGEMENT}/subscriptions/{login['subscription']}/resourceGroups/{group}"
        path = f"/providers/Microsoft.Resources/deployments/{DEPLOYMENT}?api-version=2022-09-01"
        outputs = self._manage(path)["properties"]["outputs"]
        self._url = outputs["storageUrl"]["value"]
        self._workflow = f"/providers/Microsoft.Logic/workflows/{outputs['workflowName']['value']}"

    @staticmethod
    def _login(subscription: str, resource: str) -> dict:
        return az(
            "account", "get-access-token", "--subscription", subscription, "--resource", resource
        )

    def _manage(self, path: str) -> dict:
        return json.loads(call("GET", f"{self._group}{path}", self._management))

    def _blob(self, method: str, path: str, data: bytes | None = None, **headers: str) -> bytes:
        url = f"{self._url}{path}"
        return call(method, url, self._storage, data, x_ms_version="2024-11-04", **headers)

    def upload(self, period: str, file: Path) -> None:
        self._blob(
            "PUT",
            f"eingang/{quote(period)}/{file.name}",
            file.read_bytes(),
            x_ms_blob_type="BlockBlob",
            Content_Type="application/octet-stream",
        )

    def read(self, name: str) -> bytes:
        return self._blob("GET", f"berichte/{quote(name)}")

    def reports(self, period: str) -> set[str]:
        listing = ElementTree.fromstring(
            self._blob("GET", "berichte?restype=container&comp=list").removeprefix(b"\xef\xbb\xbf")
        )
        return {name for node in listing.iter("Name") if period in (name := node.text or "")}

    def steps(self, run: str) -> list[dict]:
        path = f"{self._workflow}/runs/{run}"
        while self._manage(f"{path}?api-version=2019-05-01")["properties"]["status"] == "Running":
            time.sleep(POLL_SECONDS)
        found = self._manage(f"{path}/actions?api-version=2019-05-01")["value"]
        done = [step for step in found if step["properties"]["status"] != "Skipped"]
        return sorted(done, key=lambda step: moment(step["properties"]["startTime"]))


def moment(text: str) -> datetime:
    return datetime.fromisoformat(text)


def wait_for_answer(flow: Flow, period: str, known: set[str], seconds: int) -> set[str]:
    end = time.monotonic() + seconds
    while True:
        new = flow.reports(period) - known
        if any(name.endswith(".txt") and not name.startswith("_") for name in new):
            return new
        if time.monotonic() >= end:
            raise DemoError(f"Nach {seconds} Sekunden gibt es keine Antwort.")
        time.sleep(POLL_SECONDS)


def show_steps(flow: Flow, run: str) -> None:
    steps = flow.steps(run)
    first = moment(steps[0]["properties"]["startTime"])
    print(f"\nLauf {run} im Portal, Start und Dauer der Schritte in Sekunden:")
    for step in steps:
        facts = step["properties"]
        begin = moment(facts["startTime"])
        length = (moment(facts["endTime"]) - begin).total_seconds()
        offset = (begin - first).total_seconds()
        print(f"  {offset:5.1f}  {length:5.1f}  {step['name']:<24} {facts['status']}")


def play(folder: Path, flow: Flow, out: Path, seconds: int) -> bool:
    period = folder.name
    known = flow.reports(period)
    for name in INPUT_FILES:
        flow.upload(period, folder / name)
        print(f"Hochgeladen: {period}/{name}")
    uploaded = time.monotonic()
    new = wait_for_answer(flow, period, known, seconds)
    print(f"Fertig {time.monotonic() - uploaded:.1f} Sekunden nach der letzten Datei.")
    runs = [flow.read(name).decode() for name in sorted(new) if name.startswith("_stand/")]
    for run in runs:
        show_steps(flow, run)
    answers = sorted(name for name in new if not name.startswith("_"))
    out.mkdir(parents=True, exist_ok=True)
    for name in answers:
        content = flow.read(name)
        (out / name).write_bytes(content)
        print(f"\nGespeichert: {out / name}")
        if name.endswith(".txt"):
            print(content.decode())
    return not any(name.startswith("FEHLER_") for name in answers)


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show the flow in Azure with one quarter.")
    parser.add_argument("folder", type=Path, nargs="?", default=Path("data/2026-Q4"))
    parser.add_argument("--subscription", required=True, help="Name or id of the subscription.")
    parser.add_argument("--group", default="rg-macro-rescue")
    parser.add_argument("--out", type=Path, default=Path("outbox"))
    parser.add_argument("--wait", type=int, default=180, help="Seconds to wait for the answer.")
    args = parser.parse_args(arguments)
    folder = args.folder.resolve()
    try:
        missing = [name for name in INPUT_FILES if not (folder / name).is_file()]
        if missing:
            raise DemoError(f"Es fehlen Dateien: {', '.join(missing)}.")
        good = play(folder, Flow(args.subscription, args.group), args.out, args.wait)
    except DemoError as error:
        print(error, file=sys.stderr)
        return 1
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
