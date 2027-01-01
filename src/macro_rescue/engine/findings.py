from collections import Counter
from dataclasses import dataclass

from ..contracts import Cell, Finding, SourceRef
from .collect import ONLINE, Issue, Slot
from .load import TRACKING
from .rulebook import levy_factor, media, rulebook, severity, tolerance
from .wording import LANGUAGES, MEDIA_RU, amounts, basis, deviation, issue_texts, notes

LEVELS = ("hoch", "mittel", "niedrig")


@dataclass(frozen=True)
class Draft:
    type: str
    texts: tuple[str, ...]
    sources: tuple[SourceRef, ...]
    expected: float | None = None
    actual: float | None = None
    deviation_pct: float | None = None
    amount: float = 0.0
    suffix: str = ""


class CellFindings:
    def __init__(self, cell: Cell, slot: Slot, unclear: int):
        self.cell, self.slot, self.unclear = cell, slot, unclear
        self.online = cell.key.media == ONLINE
        self.plan, self.order, self.agency, self.tracking = (
            float(round(value or 0.0))
            for value in (cell.plan, cell.order, cell.agency, cell.tracking)
        )

    def drafts(self) -> list[Draft]:
        found = [self._issue(issue) for issue in self.slot.issues]
        if self.cell.status not in ("pruefen", "fehlt"):
            return found
        checks = (
            self._not_reported(),
            self._tracked_only(),
            self._not_ordered(),
            self._not_planned(),
            self._order_deviation(),
            self._tracking_deviation(),
        )
        return found + [draft for draft in checks if draft]

    def _sources(self, *parts: str) -> tuple[SourceRef, ...]:
        return tuple(source for part in parts for source in self.slot.rows.get(part, ()))

    def _texts(self, texts: tuple[str, str, str], *parts: str) -> tuple[str, str, str]:
        known = {part: getattr(self, part) for part in parts if getattr(self, part)}
        german, english, russian = texts
        return (
            f"{german} Bekannt ist: {amounts(known, self.online, 'de')}.",
            f"{english} Known amounts: {amounts(known, self.online, 'en')}.",
            f"{russian} Известно: {amounts(known, self.online, 'ru')}.",
        )

    def _not_reported(self) -> Draft | None:
        if self.agency or not self.order or self.slot.unreadable("agency"):
            return None
        parts = ("order", "plan", "tracking")
        texts = self._texts(
            (
                "Der Auftrag fehlt im Agenturbericht, bitte bei der Agentur nachfragen.",
                "The order is missing in the agency report, please ask the agency.",
                "Заказа нет в отчёте агентства, пожалуйста, уточните у агентства.",
            ),
            *parts,
        )
        sources = self._sources(*parts)
        return Draft("fehlt_im_report", texts, sources, expected=self.order, amount=self.order)

    def _tracked_only(self) -> Draft | None:
        if self.agency or self.order or not self.tracking or self.slot.unreadable("agency"):
            return None
        value = 0.0 if self.online else self.tracking
        parts = ("tracking", "plan")
        texts = self._texts(
            (
                "Die Werbung ist gelaufen, steht aber weder im Agenturbericht "
                "noch in den Aufträgen.",
                "The advertising ran, but it is neither in the agency report nor in the orders.",
                "Реклама вышла, но её нет ни в отчёте агентства, ни в заказах.",
            ),
            *parts,
        )
        sources = self._sources(*parts)
        return Draft(
            "getrackt_nicht_gemeldet", texts, sources, expected=value or None, amount=value
        )

    def _not_ordered(self) -> Draft | None:
        if self.order or not (self.agency or self.plan) or self.slot.unreadable("order"):
            return None
        reason = (
            "Es gibt keinen gültigen Auftrag.",
            "There is no valid order.",
            "Действующего заказа нет.",
        )
        if self.slot.cancelled:
            reason = ("Der Auftrag ist storniert.", "The order was cancelled.", "Заказ отменён.")
        parts = ("agency", "plan", "tracking")
        return Draft(
            "nicht_beauftragt",
            self._texts(reason, *parts),
            self._sources(*parts) + tuple(self.slot.cancelled),
            expected=self.plan or None,
            actual=self.agency or None,
            amount=max(abs(self.agency), abs(self.plan)),
        )

    def _not_planned(self) -> Draft | None:
        if self.plan or not (self.agency or self.order) or self.slot.unreadable("plan"):
            return None
        parts = ("order", "agency", "tracking")
        texts = self._texts(
            (
                "Im Mediaplan steht dafür kein Betrag.",
                "The media plan has no amount for this.",
                "В медиаплане для этого нет суммы.",
            ),
            *parts,
        )
        return Draft(
            "nicht_geplant",
            texts,
            self._sources(*parts),
            actual=self.agency or self.order,
            amount=max(abs(self.agency), abs(self.order)),
        )

    def _order_deviation(self) -> Draft | None:
        return self._deviation("order", "agency") if self.agency and self.order else None

    def _tracking_deviation(self) -> Draft | None:
        if self.online or not self.agency or self.tracking <= 0:
            return None
        return self._deviation("agency", "tracking")

    def _deviation(self, base: str, other: str) -> Draft | None:
        expected, actual = getattr(self, base), getattr(self, other)
        limit = tolerance(self.cell.key.media)
        if abs(actual - expected) / expected <= limit:
            return None
        unreadable = self.slot.unreadable(base) + self.slot.unreadable(other)
        unclear = self.unclear if other == "tracking" and actual < expected else 0
        return Draft(
            "abweichung",
            tuple(
                deviation(other, expected, actual, limit, language)
                + notes(unreadable, unclear, language)
                for language in LANGUAGES
            ),
            self._sources(base, other),
            expected=expected,
            actual=actual,
            deviation_pct=round((actual - expected) / expected * 100, 2),
            amount=abs(actual - expected),
            suffix=other,
        )

    def _issue(self, issue: Issue) -> Draft:
        source = issue.source
        texts = issue_texts(issue.kind, issue.raw, source.file, source.row, issue.column)
        suffix = f"{source.file}-{source.row}-{issue.column}"
        return Draft("betrag_unlesbar", texts, (source,), suffix=suffix)


def _finding(cell: Cell, draft: Draft) -> Finding:
    key = cell.key
    parts = (key.period, key.brand, key.media, str(key.kw), draft.type, draft.suffix)
    levy = levy_factor(key.media) != 1 and draft.type != "betrag_unlesbar"
    tracked = levy and any(source.file == TRACKING.file for source in draft.sources)
    tail = basis(levy, rulebook()["R07"]["factor"] if tracked else None)
    german = f"{key.brand}, {key.media}, KW {key.kw}: {draft.texts[0]}"
    english = f"{key.brand}, {media()[key.media]}, week {key.kw}: {draft.texts[1]}"
    russian = f"{key.brand}, {MEDIA_RU[key.media]}, неделя {key.kw}: {draft.texts[2]}"
    return Finding(
        id="-".join(part for part in parts if part),
        type=draft.type,
        severity=severity(draft.type, draft.amount),
        key=key,
        expected=draft.expected,
        actual=draft.actual,
        deviation_pct=draft.deviation_pct,
        text_de=german + tail[0],
        text_en=english + tail[1],
        sources=draft.sources,
        text_ru=russian + tail[2],
    )


def build(cells: list[Cell], slots: dict, unclear: Counter) -> tuple[Finding, ...]:
    ranked = []
    for cell in cells:
        key = cell.key
        slot = slots[key.brand, key.media, key.kw]
        for draft in CellFindings(cell, slot, unclear[key.media, key.kw]).drafts():
            finding = _finding(cell, draft)
            ranked.append((LEVELS.index(finding.severity), -draft.amount, finding.id, finding))
    return tuple(finding for *_, finding in sorted(ranked, key=lambda entry: entry[:3]))
