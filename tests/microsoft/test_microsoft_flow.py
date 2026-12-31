import json
import re

import pytest
import service
from jsonschema import Draft4Validator

CONNECTORS = {"shared_sharepointonline", "shared_teams", "shared_office365"}


@pytest.fixture
def flow(root):
    return json.loads((root / "microsoft/power-automate/flow.json").read_text("utf-8"))


@pytest.fixture
def definition(flow):
    return flow["properties"]["definition"]


def walk(actions):
    for name, action in actions.items():
        yield name, action, actions
        yield from walk(action.get("actions", {}))
        yield from walk(action.get("else", {}).get("actions", {}))


def as_logic_app(node):
    if isinstance(node, list):
        return [as_logic_app(item) for item in node]
    if not isinstance(node, dict):
        return node
    if node.get("type") == "OpenApiConnection":
        inputs = {"host": {"connection": {"name": "x"}}, "method": "get", "path": "/x"}
        return {**node, "type": "ApiConnection", "inputs": inputs}
    return {key: as_logic_app(value) for key, value in node.items()}


def test_definition_matches_the_workflow_schema(definition, schema):
    validator = Draft4Validator(schema("workflowdefinition-2016-06-01.json"))
    assert [error.message for error in validator.iter_errors(as_logic_app(definition))] == []


def test_schema_check_finds_a_broken_action(definition, schema):
    validator = Draft4Validator(schema("workflowdefinition-2016-06-01.json"))
    definition["actions"]["Pruefung"]["type"] = "Scoop"
    assert not validator.is_valid(as_logic_app(definition))


def test_every_reference_points_to_an_existing_step(definition):
    names = [name for name, _, _ in walk(definition["actions"])]
    assert len(names) == len(set(names))
    text = json.dumps(definition, ensure_ascii=False)
    used = set(re.findall(r"(?:body|outputs|items)\('([^']+)'\)", text))
    assert used <= set(names)
    assert set(re.findall(r"parameters\('([^']+)'\)", text)) <= set(definition["parameters"])
    for _, action, siblings in walk(definition["actions"]):
        assert set(action["runAfter"]) <= set(siblings)


def test_connections_are_declared_placeholders(flow, definition):
    references = flow["properties"]["connectionReferences"]
    assert set(references) == CONNECTORS
    assert all("REPLACE_" in item["connectionName"] for item in references.values())
    hosts = [
        action["inputs"]["host"]["connectionName"]
        for _, action, _ in walk(definition["actions"])
        if action["type"] == "OpenApiConnection"
    ]
    assert set(hosts) == CONNECTORS


def test_flow_waits_for_exactly_the_files_of_the_function(definition):
    step = definition["actions"]["Pruefung"]["actions"]["Nur_Eingabedateien"]
    trigger = definition["triggers"]["Datei_im_Eingang"]
    for expression in (step["inputs"]["where"], trigger["conditions"][0]["expression"]):
        assert set(re.findall(r"'([\w.]+\.(?:xlsx|csv))'", expression)) == set(
            service.EXPECTED_FILES
        )
    condition = json.dumps(definition["actions"]["Pruefung"]["actions"]["Quartal_vollstaendig"])
    assert "length(body('Nur_Eingabedateien'))\", 5" in condition


def test_key_is_secret_and_errors_reach_the_owner(definition):
    assert definition["parameters"]["FunctionKey"] == {"type": "SecureString"}
    steps = {name: action for name, action, _ in walk(definition["actions"])}
    secure = steps["Bericht_anfordern"]["runtimeConfiguration"]["secureData"]
    assert secure == {"properties": ["inputs"]}
    assert definition["actions"]["Fehler_melden"]["runAfter"] == {
        "Pruefung": ["Failed", "TimedOut"]
    }
    mail = steps["Verantwortliche_informieren"]["inputs"]["parameters"]
    assert mail["emailMessage/To"] == "@parameters('OwnerMail')"
    assert steps["Lauf_als_Fehler_beenden"]["inputs"]["runStatus"] == "Failed"


def test_report_folder_is_outside_the_inbox(definition):
    parameters = definition["parameters"]
    inbox = parameters["InboxFolder"]["defaultValue"]
    assert not parameters["ReportFolder"]["defaultValue"].startswith(inbox)


def test_flow_asks_once_and_waits_two_minutes(definition, root):
    step = {name: action for name, action, _ in walk(definition["actions"])}["Bericht_anfordern"]
    assert step["inputs"]["retryPolicy"] == {"type": "none"}
    assert step["limit"] == {"timeout": "PT2M"}
    guide = (root / "microsoft/power-automate/README.md").read_text("utf-8")
    assert "höchstens zwei Minuten" in guide
