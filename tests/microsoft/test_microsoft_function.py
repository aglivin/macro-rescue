import base64
import io
import json
import threading
import time
import zipfile
from dataclasses import replace

import pytest
import service
import yaml
from build_function_package import build
from jsonschema import Draft4Validator

from macro_rescue.contracts import BrandMatch, CellKey, Finding, Rule, RunResult, Skipped, SourceRef

SOURCE = SourceRef("mediaplan.xlsx", "Mediaplan", 17, "Tarkona;TV")
KEY = CellKey("2026-Q4", "Tarkona", "TV", 41)
FINDING = Finding("F1", "abweichung", "hoch", KEY, 100.0, 90.0, -10.0, "de", "en", (SOURCE,), "ru")


SKIPPED = Skipped(SOURCE, "KW 12 liegt nicht in 2026-Q4.")


class EngineError(Exception):
    pass


EngineError.__module__ = "macro_rescue.engine.errors"


def workbook(entry: str = "xl/workbook.xml") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        book.writestr(entry, "<workbook/>")
    return buffer.getvalue()


def request_body(**changes) -> dict:
    contents = {
        name: workbook() if name.endswith(".xlsx") else b"a;b\n1;2\n"
        for name in service.EXPECTED_FILES
    }
    contents.update(changes.pop("contents", {}))
    files = [
        {"name": name, "content_base64": base64.b64encode(content).decode()}
        for name, content in contents.items()
        if content is not None
    ]
    return {"period": "2026-Q4", "files": files, **changes}


def fake_run(folder, profile="corrected", fixes=None, resolver=None):
    names = sorted(path.name for path in folder.iterdir())
    assert names == sorted(service.EXPECTED_FILES)
    return RunResult(
        folder.name, profile, (), (FINDING,), (), {"auftraege.csv": 1}, 0.1, (SKIPPED,)
    )


def fake_write(result, rules, path):
    path.write_bytes(f"report {result.period} {len(rules)}".encode())


def call(body, run=fake_run, write=fake_write):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return service.reconcile(raw, lambda: service.Tools(run, write, ["R01"]))


def openapi_schema(root, name):
    spec = yaml.safe_load((root / "microsoft/copilot-agent/openapi.yaml").read_text("utf-8"))
    text = json.dumps({"$ref": f"#/components/schemas/{name}", "components": spec["components"]})
    return json.loads(text, object_hook=nullable)


def nullable(node):
    if node.pop("nullable", False):
        node["type"] = [node["type"], "null"]
    return node


def test_reconcile_returns_findings_and_report(root):
    reply = call(request_body())
    assert reply.status == 200
    assert reply.body["finding_count"] == 1
    assert reply.body["findings"][0]["sources"][0]["row"] == 17
    assert reply.body["skipped_count"] == 1
    assert reply.body["skipped"][0]["reason"] == "KW 12 liegt nicht in 2026-Q4."
    assert reply.body["skipped"][0]["source"]["row"] == 17
    assert reply.body["report_name"] == "Werbecontrolling_2026-Q4.xlsx"
    assert base64.b64decode(reply.body["report_base64"]) == b"report 2026-Q4 1"
    assert reply.body["model_used"] is False
    Draft4Validator(openapi_schema(root, "ReconcileResponse")).validate(
        json.loads(json.dumps(reply.body))
    )


def test_the_answer_keeps_its_two_languages():
    finding = call(request_body()).body["findings"][0]
    assert finding == {k: v for k, v in FINDING.to_dict().items() if k != "text_ru"}


def test_profile_is_passed_to_the_engine():
    assert call(request_body(profile="legacy")).body["profile"] == "legacy"


@pytest.mark.parametrize(
    ("body", "status", "code", "part"),
    [
        (b"", 400, "kein_json", "JSON"),
        (b"[1]", 400, "kein_json", "JSON"),
        (b"[" * 100_000, 400, "kein_json", "JSON"),
        (request_body(period="2026-Q5"), 400, "quartal_ungueltig", "2026-Q4"),
        (request_body(period="../../etc"), 400, "quartal_ungueltig", "Quartal"),
        (request_body(period="2026-Q4\n"), 400, "quartal_ungueltig", "Quartal"),
        (request_body(profile="x"), 400, "profil_ungueltig", "legacy"),
        (request_body(files=None), 400, "dateien_fehlen", "Liste"),
        (request_body(files=["x"]), 400, "datei_unbekannt", "mediaplan.xlsx"),
        (request_body(contents={"auftraege.csv": None}), 400, "dateien_fehlen", "auftraege.csv"),
        (request_body(contents={"../x.csv": b"1"}), 400, "datei_unbekannt", "nicht erlaubt"),
        (request_body(contents={"auftraege.csv": b" "}), 422, "datei_defekt", "leer"),
        (request_body(contents={"auftraege.csv": workbook()}), 422, "datei_defekt", "CSV"),
        (request_body(contents={"mediaplan.xlsx": b"kaputt"}), 422, "datei_defekt", "mediaplan"),
        (request_body(contents={"mediaplan.xlsx": workbook("a")}), 422, "datei_defekt", "Excel"),
    ],
)
def test_bad_input_gives_a_clear_german_error(body, status, code, part, root):
    reply = call(body)
    assert reply.status == status
    assert reply.body["error"]["code"] == code
    assert part in reply.body["error"]["message"]
    Draft4Validator(openapi_schema(root, "Error")).validate(reply.body)


def test_duplicate_file_and_broken_base64():
    body = request_body()
    body["files"].append(body["files"][0])
    assert call(body).body["error"]["code"] == "datei_doppelt"
    body = request_body()
    body["files"][1]["content_base64"] = "%%%"
    reply = call(body)
    assert reply.body["error"]["code"] == "datei_defekt"
    assert "auftraege.csv" in reply.body["error"]["message"]


def test_size_limit(monkeypatch):
    monkeypatch.setattr(service, "MAX_BODY_BYTES", 10)
    reply = call(request_body())
    assert (reply.status, reply.body["error"]["code"]) == (413, "zu_gross")


def test_unexpected_error_leaks_nothing():
    def broken(folder, **_):
        raise ValueError(f"secret detail in {folder}")

    reply = call(request_body(), run=broken)
    assert reply.status == 500
    text = json.dumps(reply.body)
    assert "secret" not in text
    assert "/" not in text
    assert "Traceback" not in text


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("mediaplan.xlsx: Spalte Netto fehlt.", "mediaplan.xlsx: Spalte Netto fehlt."),
        ("{folder}/mediaplan.xlsx: Spalte Netto fehlt.", "nicht den erwarteten Aufbau"),
        ("", "nicht den erwarteten Aufbau"),
    ],
)
def test_engine_message_is_shown_without_a_path(message, expected):
    def broken(folder, **_):
        raise EngineError(message.format(folder=folder))

    reply = call(request_body(), run=broken)
    assert reply.status == 422
    assert expected in reply.body["error"]["message"]
    assert "/" not in reply.body["error"]["message"]


def test_failed_report_gives_no_half_result():
    def broken(result, rules, path):
        raise OSError("disk full")

    reply = call(request_body(), write=broken)
    assert reply.status == 500
    assert set(reply.body) == {"error"}


def test_health(root):
    good = service.health(["R01"], True, False)
    bad = service.health([], False, True)
    assert (good.status, bad.status) == (200, 503)
    for reply in (good, bad):
        Draft4Validator(openapi_schema(root, "Health")).validate(reply.body)


def test_function_app_routes_and_responses(monkeypatch):
    func = pytest.importorskip("azure.functions")
    import function_app

    routes = {}
    for item in function_app.app.get_functions():
        trigger = item.get_trigger()
        routes[trigger.route] = (trigger.methods[0].value, trigger.auth_level.value)
    assert {path: method for path, (method, _) in routes.items()} == {
        "reconcile": "POST",
        "health": "GET",
    }
    assert {str(level).upper() for _, level in routes.values()} == {"FUNCTION"}
    response = function_app.respond(service.Reply(400, {"error": {"message": "für"}}))
    assert isinstance(response, func.HttpResponse)
    assert response.status_code == 400
    assert json.loads(response.get_body())["error"]["message"] == "für"


def test_function_reads_the_rules_of_the_site(root, tmp_path):
    assert len(service.read_rules(root / "site" / "data" / "rules.json", Rule)) == 15
    assert service.read_rules(tmp_path / "rules.json", Rule) == []


def test_package_holds_engine_rules_and_function(root, tmp_path):
    for folder in ("microsoft/function", "src/macro_rescue/engine/__pycache__", "site/data"):
        (tmp_path / folder).mkdir(parents=True)
    for source in (root / "microsoft/function").glob("*.*"):
        (tmp_path / "microsoft/function" / source.name).write_bytes(source.read_bytes())
    (tmp_path / "src/macro_rescue/engine/rules.yaml").write_text("a: 1")
    (tmp_path / "src/macro_rescue/engine/__pycache__/x.pyc").write_text("")
    target = tmp_path / "dist/function.zip"
    with pytest.raises(SystemExit, match=r"rules\.json"):
        build(tmp_path, target)
    (tmp_path / "site/data/rules.json").write_text("[]")
    build(tmp_path, target)
    modes = {entry.external_attr >> 16 for entry in zipfile.ZipFile(target).infolist()}
    assert modes == {0o100644}
    assert set(zipfile.ZipFile(target).namelist()) == {
        "function_app.py",
        "service.py",
        "host.json",
        "requirements.txt",
        "rules.json",
        "macro_rescue/engine/rules.yaml",
    }


def test_slow_model_sends_the_texts_to_review():
    release = threading.Event()
    texts = [(SOURCE, "Tarkonna"), (SOURCE, "Brenhoff")]
    try:
        found = service.with_deadline(lambda _: release.wait(10), 0.05)(texts)
    finally:
        release.set()
    assert [(match.text, match.brand, match.method) for match in found] == [
        ("Tarkonna", None, "review"),
        ("Brenhoff", None, "review"),
    ]


def test_fast_model_keeps_its_answer():
    answer = [BrandMatch(SOURCE, "Tarkonna", "Tarkona", "llm", 0.0, "")]
    assert service.with_deadline(lambda _: answer, 5)([(SOURCE, "Tarkonna")]) == answer


def test_model_is_not_asked_again_after_the_deadline():
    release, finished, sizes = threading.Event(), threading.Event(), []

    def slow(batch):
        sizes.append(len(batch))
        release.wait(10)
        finished.set()
        return []

    texts = [(SOURCE, "Tarkonna")] * (service.MODEL_BATCH + 1)
    found = service.with_deadline(slow, 0.05)(texts)
    release.set()
    assert finished.wait(5)
    time.sleep(0.1)
    assert len(found) == len(texts)
    assert sizes == [service.MODEL_BATCH]


def test_all_batches_are_answered_before_the_deadline():
    texts = [(SOURCE, str(number)) for number in range(2 * service.MODEL_BATCH + 1)]
    assert service.with_deadline(list, 5)(texts) == texts


def test_model_deadline_leaves_time_for_the_flow(root):
    flow = json.loads((root / "microsoft/power-automate/flow.json").read_text("utf-8"))
    assert '"timeout": "PT2M"' in json.dumps(flow)
    assert service.MODEL_SECONDS <= 60


@pytest.mark.parametrize(("method", "used"), [("llm", True), ("review", False)])
def test_model_used_means_that_the_model_answered(method, used):
    def run(folder, **options):
        match = BrandMatch(SOURCE, "Tarkonna", None, method, 0.0, "")
        return replace(fake_run(folder, **options), matches=(match,))

    assert call(request_body(), run=run).body["model_used"] is used
