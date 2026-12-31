import re
from pathlib import Path

from macro_rescue.reader import Button, Module, Sheet, Workbook

FIXTURES = Path(__file__).with_name("fixtures")
SMALL = FIXTURES / "klein.xlsm"


def book(code: str, start: str = "Los", name: str = "M", **more) -> Workbook:
    modules = (Module(name, tuple(code.strip("\n").split("\n"))), *more.pop("modules", ()))
    sheets = more.pop("sheets", (Sheet("Daten"), Sheet("tmp", "veryHidden")))
    return Workbook("alt.xlsm", modules, sheets, (Button("Daten", "Los", start),), **more)


def item(start, end, quote, kind="rule", title="Mindestbetrag", **more):
    texts = {"title_en": "Minimum amount", "what_de": "Beträge unter 50 zählen nicht."}
    texts |= {"what_en": "Amounts below 50 do not count."}
    return texts | {
        "title_de": title,
        "kind": kind,
        "line_from": start,
        "line_to": end,
        "quote": quote,
        **more,
    }


class FakeClient:
    def __init__(self, **answers):
        self.answers = answers
        self.prompts = []
        self.tasks = set()

    def ask(self, task, prompt, schema):
        self.prompts.append(prompt)
        self.tasks.add(task)
        module = re.search(r"^Modul: (\w+)", prompt, re.MULTILINE)[1]
        return schema.model_validate({"rules": self.answers.get(module, [])})
