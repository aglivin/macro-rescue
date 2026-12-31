import argparse
import json
import re
import struct
import zipfile

import build_package
import pytest
import service
import yaml
from jsonschema import Draft4Validator

APP_ID = "11111111-2222-4333-8444-555555555555"
REPORTS = "https://contoso.sharepoint.com/sites/controlling/Shared%20Documents/Berichte"


@pytest.fixture
def package():
    files = build_package.render(APP_ID, REPORTS, "https://example.org", "registration")
    return {
        name: json.loads(text) if name.endswith(".json") else yaml.safe_load(text)
        for name, text in files.items()
    }


@pytest.mark.parametrize(
    ("name", "schema_name"),
    [
        ("manifest.json", "teams-v1.31.json"),
        ("declarativeAgent.json", "declarative-agent-v1.9.json"),
        ("plugin.json", "plugin-v2.4.json"),
        ("openapi.yaml", "openapi-3.0-2024-10-18.json"),
    ],
)
def test_files_match_the_official_schemas(root, package, schema, name, schema_name):
    validator = Draft4Validator(schema(schema_name))
    raw = yaml.safe_load((root / "microsoft/copilot-agent" / name).read_text("utf-8"))
    for data in (raw, package[name]):
        assert [error.message for error in validator.iter_errors(data)] == []


def test_schema_check_finds_a_wrong_agent(package, schema):
    package["declarativeAgent.json"]["conversation_starters"] *= 3
    validator = Draft4Validator(schema("declarative-agent-v1.9.json"))
    assert not validator.is_valid(package["declarativeAgent.json"])


def test_no_unknown_top_level_properties(package, schema):
    agent, plugin = package["declarativeAgent.json"], package["plugin.json"]
    assert set(agent) <= set(schema("declarative-agent-v1.9.json")["properties"]) | {"$schema"}
    assert set(plugin) <= set(schema("plugin-v2.4.json")["properties"]) | {"$schema"}


def test_agent_only_explains(package):
    agent = package["declarativeAgent.json"]
    assert [item["name"] for item in agent["capabilities"]] == ["OneDriveAndSharePoint"]
    assert agent["capabilities"][0]["items_by_url"] == [{"url": REPORTS}]
    assert len(agent["conversation_starters"]) == 6
    assert len(agent["instructions"]) <= 8000
    for sentence in ("Rechne nie", "Datei, Blatt und Zeile", "steht nicht in den Daten"):
        assert sentence in agent["instructions"]


def test_plugin_calls_only_the_status_operation(package):
    plugin, spec = package["plugin.json"], package["openapi.yaml"]
    operations = {
        operation["operationId"]: method
        for path in spec["paths"].values()
        for method, operation in path.items()
    }
    names = {item["name"] for item in plugin["functions"]}
    assert names == set(plugin["runtimes"][0]["run_for_functions"]) == {"getHealth"}
    assert operations == {"getHealth": "get", "reconcileQuarter": "post"}
    assert spec["servers"] == [{"url": "https://example.org/api"}]
    assert spec["components"]["schemas"]["FileName"]["enum"] == list(service.EXPECTED_FILES)


def test_references_between_the_files(package):
    reference = package["manifest.json"]["copilotAgents"]["declarativeAgents"][0]
    assert reference["file"] in package
    assert package["declarativeAgent.json"]["actions"][0]["file"] in package
    assert package["plugin.json"]["runtimes"][0]["spec"]["url"] in package


def test_zip_and_icons(tmp_path):
    target = tmp_path / "agent.zip"
    build_package.write(build_package.render(APP_ID, REPORTS, "https://e.org", "id"), target)
    with zipfile.ZipFile(target) as archive:
        names = set(archive.namelist())
        sizes = [struct.unpack(">II", archive.read(icon)[16:24]) for icon in build_package.ICONS]
    assert sizes == [(192, 192), (32, 32)]
    assert names == {
        "manifest.json",
        "declarativeAgent.json",
        "plugin.json",
        "openapi.yaml",
        "color.png",
        "outline.png",
    }


def test_leftover_placeholder_is_an_error():
    with pytest.raises(ValueError, match=re.escape("plugin.json")):
        build_package.render(APP_ID, REPORTS, "https://example.org", "REPLACE_AUTH")


@pytest.mark.parametrize("ending", ["", "/", "/api", "/api/"])
def test_function_url_gets_the_api_path_once(ending):
    url = build_package.function_url(f"https://example.org{ending}")
    files = build_package.render(APP_ID, REPORTS, url, "registration")
    spec = yaml.safe_load(files["openapi.yaml"])
    assert spec["servers"] == [{"url": "https://example.org/api"}]


@pytest.mark.parametrize(
    "value",
    [
        "http://example.org",
        "https://example.org/api/health",
        "https://example.org?code=x",
        "https://a.org?",
        "https://a.org#",
        "https://user:pw@a.org",
        "https://a.org:x",
        "https://a b.org",
    ],
)
def test_other_function_urls_are_rejected(value):
    with pytest.raises(argparse.ArgumentTypeError):
        build_package.function_url(value)
