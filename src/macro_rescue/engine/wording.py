NBSP = "\u00a0"
LANGUAGES = ("de", "en", "ru")
MEDIA_RU = {
    "TV": "ТВ",
    "Hörfunk": "Радио",
    "Print": "Пресса",
    "Außenwerbung": "Наружная реклама",
    "Kino": "Кино",
    "Online": "Онлайн",
}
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
    "ru": {
        "plan": "по плану {}",
        "order": "заказано {}",
        "agency": "по отчёту агентства {}",
        "tracking": "по мониторингу рекламы {}",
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
    "ru": {
        "agency": "Сумма в отчёте агентства на {change} {side} суммы заказа",
        "tracking": "Сумма по мониторингу рекламы на {change} {side} суммы в отчёте агентства",
    },
}
SIDES = {"de": ("über", "unter"), "en": ("above", "below"), "ru": ("выше", "ниже")}
CREATIVES = {
    "de": ("Sujet", "Sujets"),
    "en": ("creative", "creatives"),
    "ru": ("креатив", "креатива", "креативов"),
}
ISSUES = {
    "text": (
        "Der Wert „{raw}“ ist nicht lesbar ({place_de}). Die Zeile ist nicht mitgezählt. "
        "Bitte den Betrag klären.",
        "The value “{raw}” is not readable ({place_en}). The row is not counted. "
        "Please clarify the amount.",
        "Значение «{raw}» не читается ({place_ru}). Строка не учтена. Пожалуйста, уточните сумму.",
    ),
    "empty": (
        "Der Wert fehlt ({place_de}). Er ist mit 0 gerechnet. Bitte den Wert klären.",
        "The value is missing ({place_en}). It is treated as 0. Please clarify it.",
        "Значения нет ({place_ru}). В расчёте оно равно 0. Пожалуйста, уточните значение.",
    ),
    "negative": (
        "Der Betrag {raw} ist negativ ({place_de}). Er ist nicht mitgezählt. "
        "Bitte prüfen, ob es eine Gutschrift ist.",
        "The amount {raw} is negative ({place_en}). It is not counted. "
        "Please check whether it is a credit note.",
        "Сумма {raw} отрицательная ({place_ru}). Она не учтена. "
        "Пожалуйста, проверьте, не кредит-нота ли это.",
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
    "ru": {
        "unreadable": (
            " Внимание: {} сумма не читается. Итог неполный.",
            " Внимание: {} суммы не читаются. Итог неполный.",
            " Внимание: {} сумм не читаются. Итог неполный.",
        ),
        "unclear": (
            " На этой неделе {} текст с неясной маркой, он не учтён.",
            " На этой неделе {} текста с неясной маркой, они не учтены.",
            " На этой неделе {} текстов с неясной маркой, они не учтены.",
        ),
    },
}


def form(count: int, language: str) -> int:
    if language != "ru":
        return int(count != 1)
    if count % 10 == 1 and count % 100 != 11:
        return 0
    return 1 if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14) else 2


def euro(value: float, language: str) -> str:
    text = f"{value:,.0f}"
    if language == "ru":
        return f"{text.replace(',', NBSP)}{NBSP}€"
    return f"{text.replace(',', '.')} €" if language == "de" else f"EUR {text}"


def percent(value: float, language: str, digits: int = 1) -> str:
    text = f"{abs(value) * 100:.{digits}f}"
    if language == "ru":
        return f"{text.replace('.', ',')}{NBSP}%"
    return f"{text.replace('.', ',')} %" if language == "de" else f"{text}%"


def _creatives(count: float, language: str) -> str:
    return f"{count:.0f} {CREATIVES[language][form(round(count), language)]}"


def amounts(known: dict[str, float], online: bool, language: str) -> str:
    return ", ".join(
        KNOWN[language][part].format(
            _creatives(value, language) if online and part == "tracking" else euro(value, language)
        )
        for part, value in known.items()
    )


def deviation(part: str, expected: float, actual: float, limit: float, language: str) -> str:
    above, below = SIDES[language]
    change = (actual - expected) / expected
    digits = 2 if f"{abs(change):.3f}" == f"{limit:.3f}" else 1
    start = DEVIATION[language][part].format(
        change=percent(change, language, digits), side=above if change > 0 else below
    )
    old, new = euro(expected, language), euro(actual, language)
    allowed = percent(limit, language, 0)
    if language == "de":
        return f"{start}: {new} statt {old}. Erlaubt sind {allowed}."
    if language == "ru":
        return f"{start}: {new} вместо {old}. Допуск: {allowed}."
    return f"{start}: {new} instead of {old}. The tolerance is {allowed}."


def basis(levy: bool, factor: float | None) -> tuple[str, str, str]:
    german, english, russian = "", "", ""
    if levy:
        german += " Beträge mit Werbeabgabe."
        english += " Amounts include the advertising levy."
        russian += " Суммы указаны с рекламным сбором."
    if factor:
        comma = str(factor).replace(".", ",")
        german += f" Werbetracking ist der Bruttowerbewert mal {comma}."
        english += f" Tracked amounts are the gross value times {factor}."
        russian += (
            f" Сумма по мониторингу рекламы: валовая стоимость рекламы, умноженная на {comma}."
        )
    return german, english, russian


def notes(unreadable: int, unclear: int, language: str) -> str:
    counts = {"unreadable": unreadable, "unclear": unclear}
    return "".join(
        NOTES[language][kind][form(count, language)].format(count)
        for kind, count in counts.items()
        if count
    )


def issue_texts(kind: str, raw: str, file: str, row: int, column: str) -> tuple[str, ...]:
    places = {
        "place_de": f"{file}, Zeile {row}, Spalte „{column}“",
        "place_en": f"{file}, row {row}, column {column}",
        "place_ru": f"{file}, строка {row}, столбец «{column}»",
    }
    return tuple(text.format(raw=raw, **places) for text in ISSUES[kind])
