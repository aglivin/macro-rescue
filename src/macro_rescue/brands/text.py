from .vocabulary import fold, vocabulary


def normalise(text: str) -> str:
    known = vocabulary()
    joinable = known.spellings.keys() | set(known.false_friends) | known.unsure.keys()
    words = fold(text).split()
    result: list[str] = []
    position = 0
    while position < len(words):
        pair = "".join(words[position : position + 2])
        if position + 1 < len(words) and pair in joinable:
            result.append(pair)
            position += 2
        else:
            result.append(words[position])
            position += 1
    return " ".join(result)
