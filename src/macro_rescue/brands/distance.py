def levenshtein(first: str, second: str) -> int:
    before: list[int] = []
    previous = list(range(len(second) + 1))
    for i, a in enumerate(first, 1):
        current = [i]
        for j, b in enumerate(second, 1):
            cost = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a != b))
            if i > 1 and j > 1 and a == second[j - 2] and first[i - 2] == b:
                cost = min(cost, before[j - 2] + 1)
            current.append(cost)
        before, previous = previous, current
    return previous[-1]


def highest_similarity(first: str, second: str) -> float:
    """Upper bound of `similarity`, from the letters both words share."""
    longest = max(len(first), len(second))
    shared = sum(min(first.count(letter), second.count(letter)) for letter in set(second))
    return 1 - (longest - shared) / longest if longest else 0.0


def similarity(first: str, second: str) -> float:
    longest = max(len(first), len(second))
    return 1 - levenshtein(first, second) / longest if longest else 0.0
