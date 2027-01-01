import json
import re

import pytest
import service
from jsonschema import Draft4Validator

SHARED_STEPS = {
    "Dateien_vorbereiten",
    "Pruefung",
    "Kurz_warten",
    "Quartal",
    "Dateien_im_Ordner",
    "Nur_Eingabedateien",
    "Nummern",
    "Quartal_vollstaendig",
    "Dateien_lesen",
    "Dateiinhalt",
    "Datei_anhaengen",
    "Bericht_anfordern",
    "Bericht_speichern",
    "Fehler_melden",
    "Grund",
    "Lauf_als_Fehler_beenden",
}


@pytest.fixture
def definition(root):
    return json.loads((root / "microsoft/logic-app/workflow.json").read_text("utf-8"))


@pytest.fixture
def steps(definition):
    return {name: action for name, action, _ in walk(definition["actions"])}


@pytest.fixture
def bicep(root):
    return (root / "infra/logic-app.bicep").read_text("utf-8")


def walk(actions):
    for name, action in actions.items():
        yield name, action, actions
        yield from walk(action.get("actions", {}))
        yield from walk(action.get("else", {}).get("actions", {}))


def test_definition_matches_the_workflow_schema(definition, schema):
    validator = Draft4Validator(schema("workflowdefinition-2016-06-01.json"))
    assert [error.message for error in validator.iter_errors(definition)] == []


def test_every_reference_points_to_an_existing_step(definition):
    names = [name for name, _, _ in walk(definition["actions"])]
    assert len(names) == len(set(names))
    text = json.dumps(definition, ensure_ascii=False)
    assert set(re.findall(r"(?:body|outputs|items)\('([^']+)'\)", text)) <= set(names)
    assert set(re.findall(r"parameters\('([^']+)'\)", text)) <= set(definition["parameters"])
    for _, action, siblings in walk(definition["actions"]):
        assert set(action["runAfter"]) <= set(siblings)


def test_steps_have_the_names_of_the_power_automate_flow(steps, root):
    flow = json.loads((root / "microsoft/power-automate/flow.json").read_text("utf-8"))
    other = {name for name, _, _ in walk(flow["properties"]["definition"]["actions"])}
    assert set(steps) & other == SHARED_STEPS


def test_both_flows_send_the_same_request(steps, root):
    flow = json.loads((root / "microsoft/power-automate/flow.json").read_text("utf-8"))
    other = {name: step for name, step, _ in walk(flow["properties"]["definition"]["actions"])}
    for key in ("inputs", "limit", "runtimeConfiguration"):
        assert steps["Bericht_anfordern"][key] == other["Bericht_anfordern"][key]


def test_flow_and_subscription_wait_for_the_files_of_the_function(steps, bicep):
    where = steps["Nur_Eingabedateien"]["inputs"]["where"]
    assert set(re.findall(r"'([\w.]+\.(?:xlsx|csv))'", where)) == set(service.EXPECTED_FILES)
    listed = re.search(r"var inputFiles = \[(.*?)\]", bicep).group(1)
    assert set(re.findall(r"'([^']+)'", listed)) == set(service.EXPECTED_FILES)
    count = steps["Quartal_vollstaendig"]["expression"]["and"][0]["equals"]
    assert count == ["@length(body('Nur_Eingabedateien'))", len(service.EXPECTED_FILES)]


def test_only_the_run_of_the_last_file_goes_on(steps):
    last = steps["Quartal_vollstaendig"]["expression"]["and"][1]["equals"]
    assert last == [
        "@last(body('Letzte_Datei'))?['ETag']",
        "@triggerBody()?[0]?['data']?['eTag']",
    ]


def test_a_state_is_claimed_once_before_the_function_is_called(steps):
    claim = steps["Stand_merken"]["inputs"]
    assert claim["headers"]["If-None-Match"] == "*"
    assert claim["retryPolicy"] == {"type": "none"}
    assert "data']?['eTag']" in claim["uri"]
    assert steps["Dateien_lesen"]["runAfter"] == {"Stand_merken": ["Succeeded"]}
    duplicate = steps["Schon_geprueft"]
    assert [item["equals"][1] for item in duplicate["expression"]["or"]] == [409, 412]
    assert duplicate["actions"]["Doppelten_Lauf_beenden"]["inputs"] == {"runStatus": "Succeeded"}


def test_files_are_read_as_bytes(steps):
    assert steps["Dateiinhalt"]["inputs"]["queries"]["inferContentType"] is False
    value = steps["Datei_anhaengen"]["inputs"]["value"]
    assert value["content_base64"] == "@body('Dateiinhalt')?['$content']"


def test_event_grid_gets_its_answer_before_the_work_starts(definition):
    answer = definition["actions"]["Antwort_an_Event_Grid"]
    assert answer["runAfter"] == {}
    assert answer["inputs"]["statusCode"] == 200
    assert "validationCode" in answer["inputs"]["body"]["validationResponse"]
    assert "runtimeConfiguration" not in definition["triggers"]["Datei_im_Eingang"]


def test_every_failure_leaves_a_text_and_a_failed_run(definition, steps):
    assert definition["actions"]["Fehler_melden"]["runAfter"] == {
        "Pruefung": ["Failed", "TimedOut"]
    }
    assert "berichte/FEHLER_" in steps["Fehler_speichern"]["inputs"]["uri"]
    assert steps["Fehler_speichern"]["runAfter"] == {"Grund": ["Succeeded", "Failed"]}
    assert steps["Lauf_als_Fehler_beenden"]["inputs"]["runStatus"] == "Failed"


def test_the_key_stays_secret(definition, steps, bicep):
    assert definition["parameters"]["FunctionKey"] == {"type": "SecureString"}
    users = [
        name for name, step in steps.items() if "FunctionKey" in json.dumps(step.get("inputs"))
    ]
    assert users == ["Bericht_anfordern"]
    secure = steps["Bericht_anfordern"]["runtimeConfiguration"]["secureData"]
    assert secure == {"properties": ["inputs"]}
    outputs = [line for line in bicep.splitlines() if line.startswith("output ")]
    assert len(outputs) == 2
    assert not any(word in line.lower() for line in outputs for word in ("key", "callback", "sig"))


def test_storage_is_reached_only_with_the_managed_identity(definition, bicep):
    for name, step, _ in walk(definition["actions"]):
        if step["type"] == "Http" and name != "Bericht_anfordern":
            assert step["inputs"]["authentication"]["type"] == "ManagedServiceIdentity"
    assert "allowSharedKeyAccess: false" in bicep
    assert "allowBlobPublicAccess: false" in bicep
    assert "name: 'managedIdentityAuth'" in bicep


def test_the_flow_may_read_the_inbox_and_write_only_reports(bicep):
    assignments = re.findall(r"scope: (\S+)\n  properties: \{\n    principalId: (\S+)", bicep)
    assert assignments == [
        ("storage::blobs::inbox", "workflow.identity.principalId"),
        ("storage::blobs::reports", "workflow.identity.principalId"),
        ("storage", "principalId"),
    ]
    assert "guid(storage::blobs::inbox.id, workflow.id, roles.storageBlobDataReader)" in bicep


def test_template_is_cheap_and_cleans_up(bicep):
    assert re.findall(r"sku: \{\n\s+name: '([^']+)'", bicep) == ["Standard_LRS"]
    assert "param keepDays int = 30" in bicep
    assert "daysAfterModificationGreaterThan: keepDays" in bicep
    assert "loadJsonContent('../microsoft/logic-app/workflow.json')" in bicep
