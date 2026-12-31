import base64
import io
import json
from urllib.error import HTTPError, URLError

import call_function
import pytest
import service

REPORT = b"PK report"
ANSWER = {
    "finding_count": 2,
    "model_used": True,
    "report_name": "Werbecontrolling_2026-Q4.xlsx",
    "report_base64": base64.b64encode(REPORT).decode(),
}


@pytest.fixture
def quarter(tmp_path, monkeypatch):
    monkeypatch.setenv("MACRO_RESCUE_FUNCTION_URL", "https://example.org/")
    monkeypatch.setenv("MACRO_RESCUE_FUNCTION_KEY", "top-secret")
    folder = tmp_path / "2026-Q4"
    folder.mkdir()
    for name in service.EXPECTED_FILES:
        (folder / name).write_bytes(name.encode())
    return folder


def test_sends_the_quarter_and_saves_the_report(quarter, tmp_path, monkeypatch, capsys):
    seen = []

    def answer(request, timeout):
        seen.append(request)
        return io.BytesIO(json.dumps(ANSWER).encode())

    monkeypatch.setattr(call_function, "urlopen", answer)
    out = tmp_path / "out"
    assert call_function.main([str(quarter), "--out", str(out)]) == 0
    assert (out / "Werbecontrolling_2026-Q4.xlsx").read_bytes() == REPORT
    body = json.loads(seen[0].data)
    assert body["period"] == "2026-Q4"
    assert {item["name"] for item in body["files"]} == set(service.EXPECTED_FILES)
    assert seen[0].full_url == "https://example.org/api/reconcile"
    assert seen[0].get_header("X-functions-key") == "top-secret"
    printed = capsys.readouterr().out
    assert "2 Auffälligkeiten" in printed
    assert "top-secret" not in printed


@pytest.mark.parametrize(
    ("error", "text"),
    [
        (
            HTTPError("u", 422, "x", {}, io.BytesIO(b'{"error": {"message": "Datei ist leer."}}')),
            "Datei ist leer.",
        ),
        (HTTPError("u", 401, "x", {}, io.BytesIO(b"")), "401"),
        (URLError("offline"), "nicht erreichbar"),
        (TimeoutError(), "nicht erreichbar"),
    ],
)
def test_errors_are_short_and_write_nothing(quarter, tmp_path, monkeypatch, capsys, error, text):
    def fail(request, timeout):
        raise error

    monkeypatch.setattr(call_function, "urlopen", fail)
    out = tmp_path / "out"
    assert call_function.main([str(quarter), "--out", str(out)]) == 1
    assert text in capsys.readouterr().err
    assert not out.exists()


def test_missing_file_or_setting(quarter, monkeypatch, capsys):
    (quarter / "auftraege.csv").unlink()
    assert call_function.main([str(quarter)]) == 1
    assert "auftraege.csv" in capsys.readouterr().err
    (quarter / "auftraege.csv").write_bytes(b"x")
    monkeypatch.delenv("MACRO_RESCUE_FUNCTION_KEY")
    assert call_function.main([str(quarter)]) == 1
    assert "MACRO_RESCUE_FUNCTION_KEY" in capsys.readouterr().err
