import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = Path(__file__).with_name("schemas")
sys.path[:0] = [
    str(ROOT / "microsoft"),
    str(ROOT / "microsoft" / "function"),
    str(ROOT / "microsoft" / "copilot-agent"),
    str(ROOT / "microsoft" / "logic-app"),
]


@pytest.fixture
def root() -> Path:
    return ROOT


@pytest.fixture
def schema():
    return lambda name: json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
