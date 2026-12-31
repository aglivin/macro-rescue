KNOWN = {
    "de": {
        "plan": "geplant {}",
        "order": "beauftragt {}",
        "agency": "von der Agentur gemeldet {}",
        "tracking": "laut Werbetracking {}",
    },
    "en": {
        "plan": "planned {}",
        "order": "ordered {}",
        "agency": "reported by the agency {}",
        "tracking": "tracked {}",
    },
}
DEVIATION = {
    "de": {
        "agency": "Der Agenturbericht liegt {change} {side} dem Auftrag",
        "tracking": "Das Werbetracking liegt {change} {side} dem Agenturbericht",
    },
    "en": {
        "agency": "The agency report is {change} {side} the order",
        "tracking": "The advertising tracking is {change} {side} the agency report",
    },
}
ISSUES = {
    "text": (
        "Der Wert „{raw}“ ist nicht lesbar ({place_de}). Die Zeile ist nicht mitgezählt. "
        "Bitte den Betrag klären.",
        "The value “{raw}” is not readable ({place_en}). The row is not counted. "
        "Please clarify the amount.",
    ),
    "empty": (
        "Der Wert fehlt ({place_de}). Er ist mit 0 gerechnet. Bitte den Wert klären.",
        "The value is missing ({place_en}). It is treated as 0. Please clarify it.",
    ),
    "negative": (
        "Der Betrag {raw} ist negativ ({place_de}). Er ist nicht mitgezählt. "
        "Bitte prüfen, ob es eine Gutschrift ist.",
        "The amount {raw} is negative ({place_en}). It is not counted. "
        "Please check whether it is a credit note.",
    ),
}

NOTES = {
    "de": {
        "unreadable": (
            " Achtung, {} Betrag ist nicht lesbar. Die Summe ist unvollständig.",
            " Achtung, {} Beträge sind nicht lesbar. Die Summe ist unvollständig.",
        ),
        "unclear": (
            " {} Text mit unklarer Marke in dieser Woche, er ist nicht mitgezählt.",
            " {} Texte mit unklarer Marke in dieser Woche, sie sind nicht mitgezählt.",
        ),
    },
    "en": {
        "unreadable": (
            " Note, {} amount is not readable. The total is incomplete.",
            " Note, {} amounts are not readable. The total is incomplete.",
        ),
        "unclear": (
            " {} text with an unclear brand this week, it is not counted.",
            " {} texts with an unclear brand this week, they are not counted.",
        ),
    },
}


def euro(value: float, language: str) -> str:
    text = f"{value:,.0f}"
    return f"{text.replace(',', '.')} €" if language == "de" else f"EUR {text}"


def percent(value: float, language: str, digits: int = 1) -> str:
    text = f"{abs(value) * 100:.{digits}f}"
    return f"{text.replace('.', ',')} %" if language == "de" else f"{text}%"


def _creatives(count: float, language: str) -> str:
    one, many = ("Sujet", "Sujets") if language == "de" else ("creative", "creatives")
    return f"{count:.0f} {one if count == 1 else many}"


def amounts(known: dict[str, float], online: bool, language: str) -> str:
    return ", ".join(
        KNOWN[language][part].format(
            _creatives(value, language) if online and part == "tracking" else euro(value, language)
        )
        for part, value in known.items()
    )


def deviation(part: str, expected: float, actual: float, limit: float, language: str) -> str:
    above, below = ("über", "unter") if language == "de" else ("above", "below")
    change = (actual - expected) / expected
    digits = 2 if f"{abs(change):.3f}" == f"{limit:.3f}" else 1
    start = DEVIATION[language][part].format(
        change=percent(change, language, digits), side=above if change > 0 else below
    )
    old, new = euro(expected, language), euro(actual, language)
    allowed = percent(limit, language, 0)
    if language == "de":
        return f"{start}: {new} statt {old}. Erlaubt sind {allowed}."
    return f"{start}: {new} instead of {old}. The tolerance is {allowed}."


def basis(levy: bool, factor: float | None) -> tuple[str, str]:
    german, english = "", ""
    if levy:
        german += " Beträge mit Werbeabgabe."
        english += " Amounts include the advertising levy."
    if factor:
        german += f" Werbetracking ist der Bruttowerbewert mal {str(factor).replace('.', ',')}."
        english += f" Tracked amounts are the gross value times {factor}."
    return german, english


def notes(unreadable: int, unclear: int, language: str) -> str:
    counts = {"unreadable": unreadable, "unclear": unclear}
    return "".join(
        NOTES[language][kind][count > 1].format(count) for kind, count in counts.items() if count
    )


def issue_texts(kind: str, raw: str, file: str, row: int, column: str) -> tuple[str, str]:
    places = {
        "place_de": f"{file}, Zeile {row}, Spalte „{column}“",
        "place_en": f"{file}, row {row}, column {column}",
    }
    german, english = ISSUES[kind]
    return german.format(raw=raw, **places), english.format(raw=raw, **places)
