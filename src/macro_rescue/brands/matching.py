from collections.abc import Callable
from dataclasses import replace
from itertools import pairwise

from ..contracts import BrandMatch, SourceRef
from .distance import highest_similarity, similarity
from .text import normalise
from .vocabulary import Vocabulary, fold, vocabulary

Resolver = Callable[[list[tuple[SourceRef, str]]], list[BrandMatch]]

MIN_WINDOW = 5


def _dictionary(words: list[str], known: Vocabulary) -> list[str]:
    hits = []
    for word in words:
        for spelling, brand in known.spellings.items():
            rest = word.removeprefix(spelling)
            compound = rest != word and rest in known.products[brand]
            if word == spelling or compound:
                hits.append(brand)
    return list(dict.fromkeys(hits))


def _context(brand: str, words: list[str], known: Vocabulary) -> float:
    if known.products[brand].intersection(words):
        return known.context
    others = frozenset().union(*known.products.values()) - known.products[brand]
    return -known.context if others.intersection(words) else 0.0


def _windows(words: list[str], known: Vocabulary) -> list[tuple[str, int]]:
    free = [None if known.is_false_friend(word) else word for word in words]
    singles = [(word, 1) for word in free if word]
    pairs = [
        (left + right, 2)
        for left, right in pairwise(free)
        if left and right and not known.is_false_friend(left + right)
    ]
    return [(window, size) for window, size in singles + pairs if len(window) >= MIN_WINDOW]


def _fuzzy(words: list[str], context: list[str], known: Vocabulary) -> dict[str, float]:
    scores: dict[str, float] = {}
    for window, size in _windows(words, known):
        for name, brand in known.names.items():
            enough = known.accept if size > 1 else known.reject
            highest = round(highest_similarity(window, name) + known.context, 4)
            if highest < enough and window not in known.unsure:
                continue
            score = similarity(window, name) + _context(brand, context, known)
            score = round(min(score, 0.99), 4)
            if window in known.unsure:
                if known.unsure[window] != brand:
                    continue
                score = round((known.accept + known.reject) / 2, 4)
            if score >= enough:
                scores[brand] = max(score, scores.get(brand, 0.0))
    return scores


def similar_brands(quote: str, text: str) -> set[str]:
    """Brands that whole words of the quote resemble, judged in the context of the text."""
    if f" {fold(quote)} " not in f" {fold(text)} ":
        return set()
    return set(_fuzzy(normalise(quote).split(), normalise(text).split(), vocabulary()))


def _local(source: SourceRef, text: str) -> tuple[BrandMatch, bool]:
    known = vocabulary()
    words = normalise(text).split()

    def result(brand: str | None, method: str, score: float, reason: str) -> BrandMatch:
        return BrandMatch(source, text, brand, method, score, reason)

    def several(brands: list[str], score: float) -> BrandMatch:
        return result(None, "review", score, f"Mehrere Marken im Text: {', '.join(brands)}")

    hits = _dictionary(words, known)
    if len(hits) > 1:
        return several(hits, 1.0), False
    if hits:
        return result(hits[0], "dictionary", 1.0, "Schreibweise steht im Wörterbuch"), False
    scores = _fuzzy(words, words, known)
    if not scores:
        return result(None, "none", 0.0, "Keine eigene Marke erkannt"), False
    best = max(scores, key=scores.__getitem__)
    sure = [brand for brand, score in scores.items() if score >= known.accept]
    if len(sure) > 1:
        return several(sure, scores[best]), False
    if sure:
        return result(best, "fuzzy", scores[best], f"Ähnliche Schreibweise von {best}"), False
    reason = f"Unsicher, ähnlich zu {best}: bitte prüfen"
    return result(None, "review", scores[best], reason), True


def match(texts: list[tuple[SourceRef, str]], resolver: Resolver | None = None) -> list[BrandMatch]:
    local = [_local(source, text) for source, text in texts]
    matches = [found for found, _ in local]
    grey = [index for index, (_, unclear) in enumerate(local) if unclear]
    if resolver is None or not grey:
        return matches
    answers = resolver([texts[index] for index in grey])
    if len(answers) != len(grey):
        return matches
    for index, answer in zip(grey, answers, strict=True):
        found = matches[index]
        if answer.brand is None or answer.brand in vocabulary().brands:
            matches[index] = replace(
                found,
                brand=answer.brand,
                method=answer.method,
                reason=answer.reason,
                quote=answer.quote,
            )
    return matches
