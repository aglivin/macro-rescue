from functools import cache
from importlib import resources

import yaml


@cache
def rulebook() -> dict[str, dict]:
    source = resources.files(__package__).joinpath("rules.yaml")
    return {entry["rule"]: entry for entry in yaml.safe_load(source.read_text(encoding="utf-8"))}


def brands() -> list[str]:
    return rulebook()["R02"]["brands"]


def media() -> dict[str, str]:
    return rulebook()["R02"]["media"]


def levy_factor(medium: str) -> float:
    entry = rulebook()["R06"]
    return 1.0 if medium in entry["exempt"] else 1 + entry["levy"]


def tolerance(medium: str) -> float:
    entry = rulebook()["R04"]
    return entry["by_media"].get(medium, entry["default"])


def severity(kind: str, amount: float) -> str:
    limits = rulebook()["E01"]["severity"][kind]
    return next((level for level, limit in limits.items() if amount >= limit), "niedrig")
