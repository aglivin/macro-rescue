import io
import json
from urllib.error import HTTPError

import demo_flow
import pytest
import service

STORAGE = "https://store.example.org/"
REPORT = "Werbecontrolling_2026-Q4_20270101-120000"
ERROR = "FEHLER_2026-Q4_20270101-120000"
CALL = ["--subscription", "Demo", "--wait", "1"]
STEPS = [
    {
        "name": "Bericht_speichern",
        "start": "2027-01-01T12:00:12.5Z",
        "end": "2027-01-01T12:00:12.7Z",
    },
    {"name": "Quartal", "start": "2027-01-01T12:00:00.1234567Z", "end": "2027-01-01T12:00:00.2Z"},
]


class Cloud:
    def __init__(self, written):
        self.written = written
        self.uploads = []
        self.blobs = {
            "_stand/2026-Q4/old.txt": b"old-run",
            "Werbecontrolling_2026-Q4_old.txt": b"x",
        }

    def az(self, *arguments):
        assert arguments[arguments.index("--subscription") + 1] == "Demo"
        return {"accessToken": "top-secret", "subscription": "sub-id"}

    def open(self, request, timeout):
        assert request.get_header("Authorization") == "Bearer top-secret"
        url = request.full_url
        if request.method == "PUT":
            self.uploads.append(url.removeprefix(f"{STORAGE}eingang/"))
            if len(self.uploads) == len(service.EXPECTED_FILES):
                self.blobs |= self.written
            return io.BytesIO(b"")
        return io.BytesIO(self.read(url))

    def read(self, url):
        if "comp=list" in url:
            names = "".join(f"<Blob><Name>{name}</Name></Blob>" for name in self.blobs)
            return f"\ufeff<R><Blobs>{names}</Blobs></R>".encode()
        if url.startswith(STORAGE):
            return self.blobs[url.removeprefix(f"{STORAGE}berichte/")]
        return json.dumps(self.manage(url)).encode()

    def manage(self, url):
        assert url.startswith("https://management.azure.com/subscriptions/sub-id/")
        if "/deployments/" in url:
            outputs = {"workflowName": {"value": "flow"}, "storageUrl": {"value": STORAGE}}
            return {"properties": {"outputs": outputs}}
        assert "/runs/new-run" in url
        if "/actions" not in url:
            return {"properties": {"status": "Succeeded"}}
        done = [
            {
                "name": step["name"],
                "properties": {
                    "status": "Succeeded",
                    "startTime": step["start"],
                    "endTime": step["end"],
                },
            }
            for step in STEPS
        ]
        return {"value": [*done, {"name": "Grund", "properties": {"status": "Skipped"}}]}


@pytest.fixture
def quarter(tmp_path):
    folder = tmp_path / "2026-Q4"
    folder.mkdir()
    for name in service.EXPECTED_FILES:
        (folder / name).write_bytes(name.encode())
    return folder


@pytest.fixture
def connect(monkeypatch):
    def start(written):
        cloud = Cloud({"_stand/2026-Q4/new.txt": b"new-run", **written})
        monkeypatch.setattr(demo_flow, "az", cloud.az)
        monkeypatch.setattr(demo_flow, "urlopen", cloud.open)
        monkeypatch.setattr(demo_flow, "POLL_SECONDS", 0)
        return cloud

    return start


def test_uploads_waits_and_downloads_report_and_message(quarter, connect, tmp_path, capsys):
    cloud = connect({f"{REPORT}.xlsx": b"PK", f"{REPORT}.txt": b"50 Auff\xc3\xa4lligkeiten"})
    out = tmp_path / "out"
    assert demo_flow.main([str(quarter), "--out", str(out), *CALL]) == 0
    assert cloud.uploads == [f"2026-Q4/{name}" for name in service.EXPECTED_FILES]
    assert {path.name for path in out.iterdir()} == {f"{REPORT}.xlsx", f"{REPORT}.txt"}
    printed = capsys.readouterr().out
    assert "50 Auffälligkeiten" in printed
    assert printed.index("Quartal ") < printed.index("Bericht_speichern")
    assert "Grund" not in printed
    assert "top-secret" not in printed


def test_an_error_text_is_shown_and_ends_with_an_error(quarter, connect, tmp_path, capsys):
    connect({f"{ERROR}.txt": b"Grund: Datei ist leer."})
    assert demo_flow.main([str(quarter), "--out", str(tmp_path / "out"), *CALL]) == 1
    assert "Datei ist leer." in capsys.readouterr().out


def test_no_answer_in_time(quarter, connect, capsys):
    cloud = connect({})
    cloud.written = {}
    assert demo_flow.main([str(quarter), "--subscription", "Demo", "--wait", "0"]) == 1
    assert "keine Antwort" in capsys.readouterr().err


def test_missing_file_uploads_nothing(quarter, connect, capsys):
    cloud = connect({})
    (quarter / "auftraege.csv").unlink()
    assert demo_flow.main([str(quarter), *CALL]) == 1
    assert "auftraege.csv" in capsys.readouterr().err
    assert cloud.uploads == []


def test_refused_call_shows_only_the_status(quarter, connect, monkeypatch, capsys):
    connect({})

    def refuse(request, timeout):
        raise HTTPError("https://secret.example.org", 403, "x", {}, io.BytesIO(b"details"))

    monkeypatch.setattr(demo_flow, "urlopen", refuse)
    assert demo_flow.main([str(quarter), *CALL]) == 1
    error = capsys.readouterr().err
    assert "403" in error
    assert "secret" not in error
