import pytest

from macro_rescue.engine.wording import notes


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
