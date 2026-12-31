import re

SIGN = r"(?P<sign>[-+\u2212]?)"
GERMAN = r"(?:\d{1,3}(?:[. ']\d{3})+|\d+)(?:,\d+)?"
ENGLISH = r"(?:\d{1,3}(?:[,']\d{3})+|\d+)\.\d+"
NUMBER = re.compile(rf"{SIGN} ?(?P<digits>{GERMAN}|{ENGLISH}) ?(?P<trailing>-?)")
CURRENCY = re.compile(r"€|\bEUR\b", re.IGNORECASE)
SPACES = re.compile(r"\s+")


def clean(value: object) -> str:
    return "" if value is None else SPACES.sub(" ", str(value)).strip()


def _digits(text: str) -> float:
    text = text.replace(" ", "").replace("'", "")
    if "," in text and "." in text:
        german = text.rfind(",") > text.rfind(".")
        text = text.replace(".", "").replace(",", ".") if german else text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    elif re.fullmatch(r"[1-9]\d{0,2}(\.\d{3})+", text):
        text = text.replace(".", "")
    return float(text)


def parse_amount(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    found = NUMBER.fullmatch(CURRENCY.sub("", clean(value)).strip())
    if not found or (found["sign"] and found["trailing"]):
        return None
    number = _digits(found["digits"])
    return -number if found["trailing"] or found["sign"] in ("-", "\u2212") else number


def parse_share(value: object, limited: bool = True) -> float | None:
    text = clean(value)
    percent = text.endswith("%")
    number = parse_amount(text.removesuffix("%") if percent else value)
    if number is not None and percent:
        number /= 100
    if limited and number is not None and not 0 <= number <= 1:
        return None
    return number
