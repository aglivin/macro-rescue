import pytest

from macro_rescue.engine.amounts import parse_amount, parse_share


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234,50", 1234.5),
        ("1234.5", 1234.5),
        ("1234,5", 1234.5),
        ("1,234.50", 1234.5),
        ("1.234", 1234.0),
        ("1.234.567", 1234567.0),
        ("0.125", 0.125),
        ("12.34", 12.34),
        ("1\u00a0234,50", 1234.5),
        ("1\u202f234,50 €", 1234.5),
        ("EUR 1.234,50", 1234.5),
        ("1'234.50", 1234.5),
        ("-500,00", -500.0),
        ("\u2212500", -500.0),
        ("500,00-", -500.0),
        (" 12 ", 12.0),
        (7, 7.0),
        (7.25, 7.25),
    ],
)
def test_readable_amounts(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize(
    "raw", ["k.A.", "", None, "nan", "inf", "1e5", "12,34,5", "1.23.4", "-5-", "#N/A", True, "12 x"]
)
def test_unreadable_amounts_are_never_a_number(raw):
    assert parse_amount(raw) is None


@pytest.mark.parametrize(
    ("raw", "expected"), [(0.2, 0.2), ("20 %", 0.2), ("0,2", 0.2), (15, None), ("viel", None)]
)
def test_discount_is_a_share(raw, expected):
    assert parse_share(raw) == expected
