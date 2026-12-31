import re
from dataclasses import dataclass, replace

PROCEDURE = re.compile(
    r"^(?:(?P<scope>Public|Private|Friend)\s+)?(?:Static\s+)?"
    r"(?P<what>Sub|Function|Property\s+(?:Get|Let|Set))\s+(?P<name>\w+)",
    re.IGNORECASE,
)
PROCEDURE_END = re.compile(r"^End\s+(Sub|Function|Property)\b", re.IGNORECASE)
IF_THEN = re.compile(r"^(?:Else)?If\b.*?\bThen\b", re.IGNORECASE)
ELSE = re.compile(r"\bElse\b", re.IGNORECASE)
LABEL = re.compile(r"^\s*(?:\d+\s+(?=\S)|(?!Else\s*:)[^\W\d]\w*:(?!=))", re.IGNORECASE)
LEADING_DOT = re.compile(r"(?<![\w)\]\"])\.(?=[A-Za-z])")
KEYWORD = re.compile(
    r"(?:if|elseif|else|end|select|case|for|next|do|loop|while|wend|dim|redim|const|static|public|"
    r"private|friend|sub|function|property|exit|goto|on|call|print|open|close|with|option|"
    r"attribute|type|enum|declare|erase|resume|stop)(?!\w)",
    re.IGNORECASE,
)
NAME = re.compile(r"(?<![\w.])([^\W\d]\w*)(?!\w|\s*:=)")
TARGET = re.compile(r"^(?:(?:Let|Set)\s+)?", re.IGNORECASE)


@dataclass(frozen=True)
class Statement:
    module: str
    procedure: str | None
    line_from: int
    line_to: int
    text: str
    expanded: str
    source: str


@dataclass(frozen=True)
class Procedure:
    module: str
    name: str
    what: str
    private: bool
    line_from: int
    line_to: int

    @property
    def key(self) -> str:
        return f"{self.module}.{self.name}"


@dataclass(frozen=True)
class Assignment:
    target: str
    value: str
    is_set: bool

    @property
    def variable(self) -> str | None:
        return self.target.lower() if self.target.isidentifier() else None


def mask(text: str) -> str:
    inside = False
    result = []
    for char in text:
        if char == '"':
            inside = not inside
            result.append(char)
        else:
            result.append(" " if inside else char)
    return "".join(result)


def _comment_start(line: str) -> int | None:
    hidden = mask(line)
    if re.match(r"\s*Rem\b", hidden, re.IGNORECASE):
        return 0
    rem = re.search(r":\s*Rem\b", hidden, re.IGNORECASE)
    starts = [
        position for position in (hidden.find("'"), rem.start() if rem else -1) if position >= 0
    ]
    return min(starts, default=None)


def without_comments(lines: tuple[str, ...]) -> tuple[str, ...]:
    result = []
    in_comment = False
    for line in lines:
        start = 0 if in_comment else _comment_start(line)
        in_comment = start is not None and line.rstrip().endswith(" _")
        result.append((line if start is None else line[:start]).rstrip())
    return tuple(result)


def closing(masked: str, start: int) -> int:
    depth = 0
    for position in range(start, len(masked)):
        depth += {"(": 1, ")": -1}.get(masked[position], 0)
        if depth == 0:
            return position
    return len(masked)


def split_top(text: str, separator: str) -> list[str]:
    masked = mask(text)
    parts, depth, start = [], 0, 0
    for position, char in enumerate(masked):
        depth += {"(": 1, ")": -1}.get(char, 0)
        named = masked[position : position + 2] == ":="
        if char == separator and depth == 0 and not named:
            parts.append(text[start:position].strip())
            start = position + 1
    return [*parts, text[start:].strip()]


def assignment(text: str) -> Assignment | None:
    start = TARGET.match(text).end()
    masked = mask(text)
    if KEYWORD.match(masked[start:]):
        return None
    depth = 0
    for position in range(start, len(masked)):
        char = masked[position]
        depth += {"(": 1, ")": -1}.get(char, 0)
        if depth:
            continue
        if char == "=":
            target = text[start:position].strip()
            return Assignment(target, text[position + 1 :].strip(), text[:4].lower() == "set ")
        if char.isspace() and masked[position:].lstrip()[:1] != "=":
            return None
        if char in '<>:"':
            return None
    return None


def names(text: str) -> set[str]:
    return {name.lower() for name in NAME.findall(mask(text))}


def _logical_lines(lines: tuple[str, ...]):
    text, start = "", 0
    for number, line in enumerate(without_comments(lines), 1):
        start = start or number
        if re.search(r"(^|\s)_$", line):
            text += line[:-1].strip() + " "
            continue
        yield start, number, (text + line.lstrip() if text else line).strip()
        text, start = "", 0
    if text:
        yield start, len(lines), text.strip()


def _split_if(text: str) -> list[str] | None:
    header = IF_THEN.match(mask(text))
    if not header:
        return None
    rest = text[header.end() :].strip()
    if not rest:
        return [text]
    head = text[: header.end()]
    if head.lower().startswith("elseif"):
        return [head, *_pieces(rest)]
    other = None if IF_THEN.match(mask(rest)) else ELSE.search(mask(rest))
    if not other:
        return [head, *_pieces(rest), "End If"]
    before, after = rest[: other.start()].rstrip(" :"), rest[other.end() :]
    return [head, *_pieces(before), "Else", *_pieces(after), "End If"]


def _pieces(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    parts = _split_if(text)
    if parts:
        return parts
    alone = re.match(r"Else\b\s*:?\s*(?=\S)", mask(text), re.IGNORECASE)
    if alone:
        return ["Else", *_pieces(text[alone.end() :])]
    first, *others = split_top(text, ":")
    if not others:
        return [first]
    cut = text.index(":", text.index(first) + len(first))
    return [*([first] if first else []), *_pieces(text[cut + 1 :])]


def _expand(text: str, receiver: str) -> str:
    masked = mask(text)
    result, last = [], 0
    for dot in LEADING_DOT.finditer(masked):
        result += [text[last : dot.start()], receiver]
        last = dot.start()
    return "".join([*result, text[last:]])


def parse(module: str, lines: tuple[str, ...]) -> tuple[list[Statement], list[Procedure]]:
    statements: list[Statement] = []
    procedures: list[Procedure] = []
    current: Procedure | None = None
    receivers: list[str] = []
    for line_from, line_to, logical in _logical_lines(lines):
        source = logical
        label = LABEL.match(mask(logical))
        for text in _pieces(logical[label.end() :] if label else logical):
            if text.lower().startswith("attribute "):
                continue
            opened = PROCEDURE.match(text)
            if opened:
                private = (opened["scope"] or "").lower() == "private"
                current = Procedure(
                    module, opened["name"], opened["what"].lower(), private, line_from, len(lines)
                )
                receivers = []
            expanded = _expand(text, receivers[-1] if receivers else "")
            name = current.name if current else None
            statements.append(Statement(module, name, line_from, line_to, text, expanded, source))
            if re.match(r"With\s", text, re.IGNORECASE):
                receivers.append(expanded[4:].strip())
            elif re.match(r"End\s+With\b", text, re.IGNORECASE) and receivers:
                receivers.pop()
            elif current and PROCEDURE_END.match(text):
                procedures.append(replace(current, line_to=line_to))
                current = None
    if current:
        procedures.append(current)
    return statements, procedures
