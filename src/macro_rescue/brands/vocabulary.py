import unicodedata
from dataclasses import dataclass
from functools import cache
from importlib import resources

import yaml

INVISIBLE = str.maketrans("", "", "\u00ad\u200b\u200c\u200d\ufeff")


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.translate(INVISIBLE).casefold())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in plain).split())


@dataclass(frozen=True)
class Vocabulary:
    brands: tuple[str, ...]
    names: dict[str, str]
    spellings: dict[str, str]
    products: dict[str, frozenset[str]]
    false_friends: tuple[str, ...]
    unsure: dict[str, str]
    accept: float
    reject: float
    context: float

    def is_false_friend(self, word: str) -> bool:
        return word.startswith(self.false_friends)


@cache
def vocabulary() -> Vocabulary:
    source = resources.files(__package__).joinpath("brands.yaml")
    data = yaml.safe_load(source.read_text(encoding="utf-8"))
    brands = data["brands"]
    names = {fold(brand): brand for brand in brands}
    variants = {fold(v): brand for brand, entry in brands.items() for v in entry["variants"]}
    return Vocabulary(
        brands=tuple(brands),
        names=names,
        spellings=names | variants,
        products={
            brand: frozenset(fold(word) for word in entry["products"])
            for brand, entry in brands.items()
        },
        false_friends=tuple(fold(word) for word in data["false_friends"]),
        unsure={fold(word): brand for word, brand in data["unsure"].items()},
        **data["thresholds"],
    )
