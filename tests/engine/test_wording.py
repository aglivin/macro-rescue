import pytest

from macro_rescue.engine.wording import amounts, basis, deviation, euro, issue_texts, notes, percent


@pytest.mark.parametrize(
    ("unreadable", "unclear", "german", "english"),
    [
        (0, 0, "", ""),
        (
            0,
            1,
            " 1 Text mit unklarer Marke in dieser Woche, er ist nicht mitgezählt.",
            " 1 text with an unclear brand this week, it is not counted.",
        ),
        (
            0,
            3,
            " 3 Texte mit unklarer Marke in dieser Woche, sie sind nicht mitgezählt.",
            " 3 texts with an unclear brand this week, they are not counted.",
        ),
        (
            1,
            0,
            " Achtung, 1 Betrag ist nicht lesbar. Die Summe ist unvollständig.",
            " Note, 1 amount is not readable. The total is incomplete.",
        ),
        (
            2,
            0,
            " Achtung, 2 Beträge sind nicht lesbar. Die Summe ist unvollständig.",
            " Note, 2 amounts are not readable. The total is incomplete.",
        ),
    ],
)
def test_notes_use_singular_and_plural(unreadable, unclear, german, english):
    assert notes(unreadable, unclear, "de") == german
    assert notes(unreadable, unclear, "en") == english


@pytest.mark.parametrize(
    ("count", "amount", "text"),
    [
        (1, "1 сумма не читается", "1 текст с неясной маркой, он не учтён"),
        (2, "2 суммы не читаются", "2 текста с неясной маркой, они не учтены"),
        (5, "5 сумм не читаются", "5 текстов с неясной маркой, они не учтены"),
        (11, "11 сумм не читаются", "11 текстов с неясной маркой, они не учтены"),
        (21, "21 сумма не читается", "21 текст с неясной маркой, он не учтён"),
        (22, "22 суммы не читаются", "22 текста с неясной маркой, они не учтены"),
    ],
)
def test_russian_notes_use_three_plural_forms(count, amount, text):
    assert notes(count, 0, "ru") == f" Внимание: {amount}. Итог неполный."
    assert notes(0, count, "ru") == f" На этой неделе {text}."


def test_russian_numbers():
    assert euro(18413.6, "ru") == "18\u00a0414\u00a0€"
    assert percent(-0.127, "ru") == "12,7\u00a0%"


def test_russian_deviation_says_the_same_as_the_german_one():
    assert deviation("agency", 1000, 875, 0.05, "ru") == (
        "Сумма в отчёте агентства на 12,5\u00a0% ниже суммы заказа: "
        "875\u00a0€ вместо 1\u00a0000\u00a0€. Допуск: 5\u00a0%."
    )
    assert "выше суммы в отчёте агентства" in deviation("tracking", 1000, 1200, 0.05, "ru")


@pytest.mark.parametrize(
    ("count", "word"), [(1, "креатив"), (3, "креатива"), (12, "креативов"), (21, "креатив")]
)
def test_russian_creatives(count, word):
    assert amounts({"tracking": count}, True, "ru") == f"по мониторингу рекламы {count} {word}"


def test_russian_basis_and_unreadable_amount():
    assert basis(True, 0.62)[2] == (
        " Суммы указаны с рекламным сбором."
        " Сумма по мониторингу рекламы: валовая стоимость рекламы, умноженная на 0,62."
    )
    text = issue_texts("text", "k.A.", "auftraege.csv", 7, "Netto")[2]
    assert text.startswith(
        "Значение «k.A.» не читается (auftraege.csv, строка 7, столбец «Netto»)."
    )
