import json
import re
from pathlib import Path

from macro_rescue.reader import Button, Module, Sheet, Workbook

FIXTURES = Path(__file__).with_name("fixtures")
SMALL = FIXTURES / "klein.xlsm"


def book(code: str, start: str = "Los", name: str = "M", **more) -> Workbook:
    modules = (Module(name, tuple(code.strip("\n").split("\n"))), *more.pop("modules", ()))
    sheets = more.pop("sheets", (Sheet("Daten"), Sheet("tmp", "veryHidden")))
    return Workbook("alt.xlsm", modules, sheets, (Button("Daten", "Los", start),), **more)


TEXTS = {
    "title_de": "Mindestbetrag",
    "title_en": "Minimum amount",
    "what_de": "Beträge unter 50 zählen nicht.",
    "what_en": "Amounts below 50 do not count.",
}
DETAILS = {
    "reason_de": "Darum.",
    "reason_en": "Because.",
    "example_de": "Aus 49 wird nichts.",
    "example_en": "49 gives nothing.",
}


def item(start, end, quote, title="Mindestbetrag", group="fachlich", **more):
    place = {"line_from": start, "line_to": end, "quote": quote, "group": group}
    return TEXTS | place | {"title_de": title} | more


def verdict(kind, title="Verdacht", **more):
    return TEXTS | DETAILS | {"verdict": kind, "title_de": title} | more


def wrong(claim="Das stimmt nicht.", field="what", **corrected):
    texts = TEXTS | DETAILS | corrected if corrected else None
    return {"wrong": [{"field": field, "claim": claim, "evidence": "Zeile 1"}], "corrected": texts}


class FakeClient:
    def __init__(self, survey=None, verdicts=None, checks=None):
        self.survey = survey or {}
        self.verdicts = verdicts or {}
        self.checks = checks or {}
        self.asked = []

    def prompts(self, task):
        return [prompt for name, prompt in self.asked if name == task]

    def ask(self, task, prompt, schema):
        self.asked.append((task, prompt))
        return schema.model_validate(getattr(self, task)(prompt))

    def rule_survey(self, prompt):
        name = re.search(r"^Prozedur: \w+\.(\w+)", prompt, re.MULTILINE)[1]
        return {"items": self.survey.get(name, [])}

    def rule_judgement(self, prompt):
        line = int(re.search(r"\(Zeile (\d+)\)", prompt)[1])
        return self.verdicts.get(line, verdict("technical"))

    def rule_dead(self, prompt):
        return TEXTS | {"title_de": "Alte Fassung"}

    def rule_check(self, prompt):
        block = prompt.split("Daten: Texte\n")[1].split("\n\nDaten:")[0]
        texts = [json.loads(line) for line in block.splitlines()]
        return {"texts": [self.checked(text) for text in texts]}

    def checked(self, text):
        found = self.checks.get(text["title_de"], {"wrong": [], "corrected": None})
        return {"number": text["number"], **found}
