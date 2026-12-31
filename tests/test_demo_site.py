import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests" / "site")]

import build_site  # noqa: E402
import inputs  # noqa: E402

PERIODS = ["2026-Q3", "2026-Q4"]


@pytest.fixture
def package(tmp_path):
    source = tmp_path / "macro_rescue"
    shutil.copytree(ROOT / "tests" / "site" / "stub", source)
    for name in ("contracts.py", "errors.py"):
        shutil.copyfile(ROOT / "src" / "macro_rescue" / name, source / name)
    (source / "brands").mkdir()
    for name in ("__init__.py", "llm.py", "brands.yaml"):
        (source / "brands" / name).touch()
    (source / "engine" / "rules.yaml").touch()
    return source


@pytest.fixture
def data(tmp_path):
    folder = tmp_path / "data"
    inputs.write_all(folder)
    return folder


def test_build_copies_everything_the_browser_needs(package, data, tmp_path):
    target = tmp_path / "py"
    manifest = build_site.build(package, data, target)
    assert json.loads((target / "manifest.json").read_text(encoding="utf-8")) == manifest
    assert "macro_rescue/engine/rules.yaml" in manifest["package"]
    assert "macro_rescue/brands/brands.yaml" in manifest["package"]
    assert "macro_rescue/report/excel.py" in manifest["package"]
    assert all((target / "package" / name).is_file() for name in manifest["package"])
    assert list(manifest["periods"]) == PERIODS
    assert manifest["periods"]["2026-Q4"]["report_rows"][0] == {
        "row": 2,
        "brand": "Tarkona",
        "kw": 41,
        "media": "TV",
        "net": 18200.5,
    }


def test_build_leaves_out_llm_and_truth(package, data, tmp_path):
    target = tmp_path / "py"
    manifest = build_site.build(package, data, target)
    assert "macro_rescue/brands/llm.py" not in manifest["package"]
    assert list(target.rglob("truth.csv")) == []


def test_package_runs_without_the_llm_and_the_reader(tmp_path):
    manifest = build_site.build(ROOT / "src" / "macro_rescue", ROOT / "data", tmp_path / "py")
    assert "macro_rescue/errors.py" in manifest["package"]
    assert "macro_rescue/brands/evaluate.py" not in manifest["package"]
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "sys.modules.update(pydantic=None, oletools=None, typer=None);"
        "from pathlib import Path; from macro_rescue.engine import run;"
        "from macro_rescue.report.excel import write;"
        "assert sys.argv[1] in sys.modules['macro_rescue'].__file__;"
        "write(run(Path(sys.argv[2])), [], Path(sys.argv[3]))"
    )
    arguments = [
        tmp_path / "py" / "package",
        tmp_path / "py" / "data" / "2026-Q4",
        tmp_path / "r.xlsx",
    ]
    subprocess.run([sys.executable, "-c", code, *map(str, arguments)], check=True)
    assert (tmp_path / "r.xlsx").is_file()


def test_vendor_archives_hold_the_packages(package, data, tmp_path):
    target = tmp_path / "py"
    manifest = build_site.build(package, data, target)
    names = [zipfile.ZipFile(target / path).namelist() for path in manifest["vendor"]]
    assert "openpyxl/__init__.py" in names[0]
    assert "et_xmlfile/__init__.py" in names[1]


def test_build_names_the_missing_file(package, data, tmp_path):
    (data / "2026-Q4" / "auftraege.csv").unlink()
    with pytest.raises(build_site.BuildError, match=r"auftraege\.csv"):
        build_site.build(package, data, tmp_path / "py")


def test_build_names_the_missing_module(package, data, tmp_path):
    (package / "report" / "excel.py").unlink()
    with pytest.raises(build_site.BuildError, match=r"report/excel\.py"):
        build_site.build(package, data, tmp_path / "py")


def test_page_loads_nothing_from_other_hosts():
    html = (SITE / "index.html").read_text(encoding="utf-8")
    assert re.findall(r'(?:src|srcset)="https?://[^"]+"', html) == []
    assert re.findall(r'<link[^>]+href="https?://[^"]+"', html) == []
    assert "Content-Security-Policy" in html
    assert re.search(r"\sstyle=|\son\w+=", html) is None


def test_scripts_never_write_html():
    for path in (SITE / "js").glob("*.js"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", text), path


def test_javascript():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    tests = sorted(str(path) for path in (ROOT / "tests" / "site").glob("*.test.mjs"))
    result = subprocess.run([node, "--test", *tests], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
