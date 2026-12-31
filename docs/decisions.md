# Decisions

## 1. A program calculates the numbers, not Copilot in Excel

Rejected: ask Copilot in Excel to check the workbook.

- Microsoft's [FAQ on Copilot in Excel](https://support.microsoft.com/en-us/office/frequently-asked-questions-about-copilot-in-excel-7a13758f-d61e-4a56-8440-f2c9a07802ec) says it can produce inaccurate results. It says: "Avoid using Copilot for decisions in sensitive areas such as finance, legal, or medical topics."
- The same page says that Copilot applies changes to the workbook without a separate approval step.
- The `COPILOT` function in cells is [no longer available since 14 September 2026](https://support.microsoft.com/en-us/office/copilot-function-5849821b-755d-4030-a38b-9e20be0cbf62).

Pages opened on 31 December 2026.

## 2. The macro result is the reference

Rejected: read the code and write what it seems to mean. Running it and comparing every cell finds what reading misses.

## 3. Repeat first, fix later

Rejected: write the correct logic directly. Then nobody can tell a wanted change from a new error.

## 4. The model only names rules and judges unclear spellings

Rejected: let the model match all texts or check the amounts. It costs more, and results could change between runs.

## 5. Azure OpenAI in the EU data zone, pay per token

Rejected: a global deployment. The texts would not stay in the EU data zone. See [`infra/`](../infra/README.md).

## 6. CI replays recorded answers

Rejected: live model calls in CI. They need secrets, cost money and can differ from run to run.

## 7. Function and flow instead of a new macro

Rejected: repair the VBA. It would again run on one PC and be hard to test.

## 8. No compiled dependency for fuzzy matching

Rejected: a matching library. The demo runs the same engine in the browser, so the engine stays small: standard library, `openpyxl` and `pyyaml`.
