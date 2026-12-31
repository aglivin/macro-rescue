import re
from dataclasses import dataclass, field

from .vba import Statement, assignment, closing, mask, names, split_top

LOOP = re.compile(r"^(?:For|Do|While)\b", re.IGNORECASE)
LOOP_END = re.compile(r"^(?:Next|Loop|Wend)\b", re.IGNORECASE)
BRANCH = re.compile(r"^(?:Else|ElseIf|Case)\b", re.IGNORECASE)
CATCH_ALL = re.compile(r"^(?:Else|Case\s+Else)$", re.IGNORECASE)
CHOICE_END = re.compile(r"^End\s+(?:If|Select)\b", re.IGNORECASE)
CHOICE = re.compile(r"^(?:If|Select\s+Case)\b", re.IGNORECASE)
CONDITION = re.compile(
    r"^(?:If|ElseIf|Select\s+Case|Case|While|Do\s+(?:While|Until)|Loop\s+\w)", re.I
)
AMOUNT = re.compile(
    r"netto|brutto|betrag|summe|preis|wert|umsatz|kosten|budget|provision|abgabe|amount|price|total",
    re.IGNORECASE,
)
INTEGER = re.compile(r"([^\W\d]\w*)(?:\([^)]*\))?(?:%|\s+As\s+Integer\b)", re.IGNORECASE)
WEEK_CALLS = {"datepart": 4, "format": 4, "weeknum": 2}
CALL = re.compile(r"(?<!\w)([^\W\d]\w*)\(")
NO_BUSINESS_NAME = re.compile(
    r"(?<!\w)(?:Worksheets|Sheets|Range|Columns|DatePart|DateDiff|DateAdd|Format|Workbooks|Dir)\(",
    re.IGNORECASE,
)
RESUME_NEXT = re.compile(r"^On\s+Error\s+Resume\s+Next\b", re.IGNORECASE)


@dataclass(frozen=True)
class Risk:
    statement: Statement
    kind: str
    value: str


@dataclass
class Block:
    is_loop: bool
    header: Statement | None = None
    branches: list[list] = field(default_factory=lambda: [[]])
    catches_all: bool = False


def _tree(statements: list[Statement]) -> Block:
    root = Block(True)
    stack = [root]
    for statement in statements:
        text = statement.text
        if LOOP.match(text) or CHOICE.match(text):
            block = Block(bool(LOOP.match(text)), statement)
            stack[-1].branches[-1].append(block)
            stack.append(block)
        elif LOOP_END.match(text) or CHOICE_END.match(text):
            if len(stack) > 1:
                stack.pop()
        elif BRANCH.match(text) and len(stack) > 1:
            stack[-1].branches.append([statement])
            stack[-1].catches_all |= bool(CATCH_ALL.match(text))
        else:
            stack[-1].branches[-1].append(statement)
    return root


def _written(item) -> str | None:
    found = assignment(item.text) if isinstance(item, Statement) else None
    return found.variable if found else None


def _always_sets(items: list, variable: str) -> bool:
    for item in items:
        if _written(item) == variable:
            return True
        if isinstance(item, Block) and not item.is_loop and item.catches_all:
            branches = item.branches
            if CHOICE.match(item.header.text) and item.header.text.lower().startswith("select"):
                branches = branches[1:]
            if all(_always_sets(branch, variable) for branch in branches):
                return True
    return False


def _flat(items: list):
    for item in items:
        if isinstance(item, Statement):
            yield item
        else:
            if item.header:
                yield item.header
            for branch in item.branches:
                yield from _flat(branch)


def _reads(statement: Statement, variable: str) -> bool:
    found = assignment(statement.text)
    if found and found.variable == variable:
        return variable in names(found.value)
    return variable in names(statement.text)


def _read_outside(items: list, variable: str) -> bool:
    for item in items:
        if isinstance(item, Statement):
            if _reads(item, variable):
                return True
        elif item.is_loop:
            if (item.header and _reads(item.header, variable)) or _read_outside(
                item.branches[0], variable
            ):
                return True
        else:
            setting = [any(_written(s) == variable for s in _flat(b)) for b in item.branches]
            if not any(setting) and _reads(item.header, variable):
                return True
            for branch, sets in zip(item.branches, setting, strict=True):
                if not sets and any(_reads(s, variable) for s in _flat(branch)):
                    return True
                direct = any(_written(s) == variable for s in branch)
                if sets and not direct and _read_outside(branch, variable):
                    return True
    return False


def _stale(loop: Block) -> list[Risk]:
    body = loop.branches[0]
    writes: dict[str, list[Statement]] = {}
    for statement in _flat(body):
        variable = _written(statement)
        if variable:
            writes.setdefault(variable, []).append(statement)
    risks = []
    for variable, statements in writes.items():
        accumulates = any(_reads(s, variable) for s in statements)
        if accumulates or _always_sets(body, variable) or not _read_outside(body, variable):
            continue
        risks += [Risk(s, "stale_variable", variable) for s in statements]
    return risks


def _loops(items: list):
    for item in items:
        if isinstance(item, Block):
            if item.is_loop:
                yield item
            for branch in item.branches:
                yield from _loops(branch)


def stale_variables(statements: list[Statement]) -> list[Risk]:
    groups: dict[tuple, list[Statement]] = {}
    for statement in statements:
        if statement.procedure:
            groups.setdefault((statement.module, statement.procedure), []).append(statement)
    found = [
        risk
        for group in groups.values()
        for loop in _loops(_tree(group).branches[0])
        for risk in _stale(loop)
    ]
    return list(dict.fromkeys(found))


def _calls_with_arguments(text: str):
    masked = mask(text)
    for call in CALL.finditer(masked):
        inside = text[call.end() : closing(masked, call.end() - 1)]
        yield call[1].lower(), split_top(inside, ",")


def _week_risks(statement: Statement) -> list[Risk]:
    risks = []
    for name, arguments in _calls_with_arguments(statement.text):
        needed = WEEK_CALLS.get(name)
        about_week = name == "weeknum" or any(a.lower() == '"ww"' for a in arguments)
        if needed and about_week and len(arguments) < needed:
            risks.append(Risk(statement, "default_week", f"{name}, {len(arguments)} Argumente"))
    return risks


def business_literals(text: str) -> list[str]:
    masked = mask(text)
    hidden = [(m.start(), closing(masked, m.end() - 1)) for m in NO_BUSINESS_NAME.finditer(masked)]
    return [
        found[1]
        for found in re.finditer(r'"([^"]*)"', text)
        if any(char.isalpha() for char in found[1])
        and not any(start <= found.start() <= end for start, end in hidden)
    ]


def _line_risks(statement: Statement) -> list[Risk]:
    text = statement.text
    risks = _week_risks(statement)
    if RESUME_NEXT.match(text):
        risks.append(Risk(statement, "errors_ignored", "On Error Resume Next"))
    if CONDITION.match(text) or re.search(r"\b(?:InStr|Like|IIf)\b", mask(text), re.IGNORECASE):
        risks += [Risk(statement, "hard_coded_name", name) for name in business_literals(text)]
    if re.search(r"(?<![\w.])Round\(", mask(text), re.IGNORECASE):
        risks.append(Risk(statement, "round_half_even", "VBA Round"))
    if re.match(r"(?:Dim|Static|Public|Private|Function|Sub)\b", text, re.IGNORECASE):
        found = [name for name in INTEGER.findall(mask(text)) if AMOUNT.search(name)]
        risks += [Risk(statement, "integer_amount", name) for name in found]
    return risks


def risks(statements: list[Statement]) -> list[Risk]:
    return [r for s in statements for r in _line_risks(s)] + stale_variables(statements)
