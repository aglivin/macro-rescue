import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT))


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "soffice: runs the macro in LibreOffice")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    from legacy.build.libreoffice import find_soffice

    if find_soffice():
        return
    for item in items:
        if item.get_closest_marker("soffice"):
            item.add_marker(pytest.mark.skip(reason="LibreOffice not found"))
