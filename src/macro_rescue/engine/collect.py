from collections import Counter
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from functools import partial

from ..brands import match
from ..brands.vocabulary import fold
from ..contracts import BrandMatch, Skipped, SourceRef
from .amounts import parse_amount, parse_share
from .load import Inputs, Row, RowProblem
from .rulebook import brands, media, rulebook
from .weeks import Quarter, iso_week, macro_week

ONLINE = "Online"
TRACKED = "Bruttowerbewert"
EUROS_ONLINE = (
    "Online wird nach Sujets gezählt, nicht nach Euro. "
    "Der Betrag im Werbetracking ist nicht mitgezählt."
)
Place = tuple[str, str, int]


@dataclass(frozen=True)
class Issue:
    source: SourceRef
    part: str
    column: str
    kind: str
    raw: str


@dataclass
class Slot:
    sums: dict[str, float] = field(default_factory=dict)
    rows: dict[str, list[SourceRef]] = field(default_factory=dict)
    cancelled: list[SourceRef] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    rules: set[str] = field(default_factory=set)

    def add(self, part: str, row: Row, *amounts: float) -> None:
        for amount in amounts:
            self.sums[part] = self.sums.get(part, 0.0) + amount
        self.rows.setdefault(part, []).append(row.source)

    def report(self, part: str, row: Row, column: str, kind: str) -> None:
        self.issues.append(Issue(row.source, part, column, kind, row.text(column)))

    def unreadable(self, part: str) -> int:
        return sum(issue.part == part and issue.kind != "negative" for issue in self.issues)


def macro_brand(text: str) -> tuple[str, bool]:
    upper = text.upper()
    listed = next((brand for brand in brands() if brand.upper() in upper), "")
    extra = rulebook()["R03"]
    if not listed and extra["macro_spelling"] in upper:
        return extra["macro_brand"], True
    return listed, False


def is_cancelled(status: str) -> bool:
    return fold(status).startswith(tuple(rulebook()["R08"]["cancel_words"]))


class Collector:
    def __init__(self, inputs: Inputs, quarter: Quarter, fixes: frozenset[str], strict: bool):
        self.inputs, self.quarter, self.fixes, self.strict = inputs, quarter, fixes, strict
        self.slots = {
            (brand, medium, week): Slot()
            for brand in brands()
            for medium in media()
            for week in quarter.weeks
        }
        self.matches: list[BrandMatch] = []
        self.skipped: list[Skipped] = []
        self.unclear: Counter[tuple[str, int]] = Counter()
        self.known = {
            "Marke": {fold(name): name for name in brands()},
            "Mediengattung": {fold(name): name for name in media()},
        }

    def run(self, resolver: Callable | None) -> "Collector":
        self._plan()
        self._orders()
        self._agency()
        self._spots(resolver)
        return self

    def _used(self, rows: list[Row]) -> list[Row]:
        if self.strict:
            return rows
        last = max((n for n, row in enumerate(rows, 1) if row.identified), default=0)
        return rows[:last]

    def _name(self, row: Row, column: str) -> str:
        if not self.strict:
            return str(row.values[column])
        name = self.known[column].get(fold(row.text(column)))
        if name is None:
            raise row.problem(f"{column} „{row.text(column)}“ ist nicht bekannt.")
        return name

    def _skip(self, problem: RowProblem) -> None:
        if self.strict:
            self.skipped.append(Skipped(problem.source, problem.reason))

    def _slot(self, row: Row) -> Slot | None:
        try:
            week = row.week()
            if self.strict and week not in self.quarter.weeks:
                raise row.problem(f"KW {week} liegt nicht in {self.quarter.period}.")
            place = self._name(row, "Marke"), self._name(row, "Mediengattung"), week
        except RowProblem as problem:
            self._skip(problem)
            return None
        return self.slots.get(place)

    def _amount(
        self, slot: Slot, part: str, row: Row, column: str, parse: Callable = parse_amount
    ) -> float | None:
        if not row.text(column):
            slot.report(part, row, column, "empty")
            return 0.0
        number = parse(row.values[column])
        if number is None:
            slot.report(part, row, column, "text")
        return number

    def _counts(self, slot: Slot, part: str, row: Row, column: str, amount: float) -> bool:
        if amount >= rulebook()["R09"]["minimum"]:
            return True
        slot.rules.add("R09")
        if amount < 0:
            slot.report(part, row, column, "negative")
        return False

    def _plan(self) -> None:
        keep = round(1 - rulebook()["R05"]["commission"], 10)
        share = partial(parse_share, limited=self.strict)
        for row in self._used(self.inputs.plan):
            slot = self._slot(row)
            if slot is None:
                continue
            gross = self._amount(slot, "plan", row, "Brutto")
            discount = self._amount(slot, "plan", row, "Rabatt", share)
            if gross is not None and discount is not None:
                slot.add("plan", row, gross * (1 - discount) * keep)

    def _orders(self) -> None:
        for row in self._used(self.inputs.orders):
            slot = self._slot(row)
            if slot is None or self._skipped(slot, row):
                continue
            amount = self._amount(slot, "order", row, "Netto")
            if amount is not None and self._counts(slot, "order", row, "Netto", amount):
                slot.add("order", row, amount)

    def _skipped(self, slot: Slot, row: Row) -> bool:
        status = str(row.values["Status"] or "")
        if not is_cancelled(status):
            return False
        slot.rules.add("R08")
        skipped = "R08" in self.fixes or status == rulebook()["R08"]["macro_word"]
        if skipped:
            slot.cancelled.append(row.source)
        return skipped

    def _agency(self) -> None:
        for row in self._used(self.inputs.agency):
            slot = self._slot(row)
            if slot is None:
                continue
            net = self._amount(slot, "agency", row, "Netto")
            levy = self._amount(slot, "agency", row, "Werbeabgabe")
            if net is not None and levy is not None:
                slot.add("agency", row, net, levy)

    def _spots(self, resolver: Callable | None) -> None:
        tracking = self._used(self.inputs.tracking)
        creatives = self._used(self.inputs.creatives)
        spots = [(row, str(row.values["Sujettext"] or "")) for row in tracking]
        spots += [(row, str(row.values["Anzeigentext"] or "")) for row in creatives]
        found = self._matched(spots, resolver)
        places = [
            self._place(row, text, brand) for (row, text), brand in zip(spots, found, strict=True)
        ]
        slots = [self.slots.get(place) if place else None for place in places]
        last = 0.0
        for row, slot in zip(tracking, slots, strict=False):
            last = self._track(row, slot, last)
        for row, slot in zip(creatives, slots[len(tracking) :], strict=True):
            if slot:
                slot.add("tracking", row, 1)

    def _matched(self, spots: list[tuple[Row, str]], resolver: Callable | None) -> list[str]:
        if "M01" not in self.fixes:
            found = [macro_brand(text) for _, text in spots]
            return ["" if extra and "R03" in self.fixes else brand for brand, extra in found]
        self.matches = match([(row.source, text) for row, text in spots], resolver)
        for (row, _), result in zip(spots, self.matches, strict=True):
            if result.method == "review":
                with suppress(RowProblem):
                    self.unclear[self._medium(row), iso_week(row.day())] += 1
        return [result.brand or "" for result in self.matches]

    def _medium(self, row: Row) -> str:
        return self._name(row, "Mediengattung") if "Mediengattung" in row.values else ONLINE

    def _place(self, row: Row, text: str, brand: str) -> Place | None:
        old_brand, extra = macro_brand(text)
        if not (brand or old_brand):
            return None
        fixed_week = "R01" in self.fixes
        try:
            day, medium = row.day(), self._medium(row)
            if self.strict and medium == ONLINE and TRACKED in row.values:
                raise row.problem(EUROS_ONLINE)
            inside = self.quarter.contains(day)
            if self.strict and not inside:
                raise row.problem(f"{day:%d.%m.%Y} liegt nicht in {self.quarter.period}.")
        except RowProblem as problem:
            if brand:
                self._skip(problem)
            return None
        week = iso_week(day) if fixed_week else macro_week(day)
        if extra:
            self._touch("R03", (old_brand, medium, week))
        listed = "" if extra else old_brand
        if "M01" in self.fixes and brand != listed:
            self._touch("M01", (brand, medium, week), (listed, medium, week))
        if iso_week(day) != macro_week(day):
            self._touch("R01", (brand, medium, iso_week(day)), (brand, medium, macro_week(day)))
        return (brand, medium, week) if brand and (inside or not fixed_week) else None

    def _touch(self, rule: str, *places: Place) -> None:
        for place in places:
            if place in self.slots:
                self.slots[place].rules.add(rule)

    def _track(self, row: Row, slot: Slot | None, last: float) -> float:
        empty = not row.text(TRACKED)
        amount = 0.0 if empty else parse_amount(row.values[TRACKED])
        if slot and (empty or amount is None):
            slot.rules.add("R11")
            if "R11" in self.fixes:
                slot.report("tracking", row, TRACKED, "empty" if empty else "text")
        if amount is None:
            if "R11" in self.fixes:
                return last
            amount = last
        if slot and not empty and self._counts(slot, "tracking", row, TRACKED, amount):
            slot.add("tracking", row, amount)
        return amount
