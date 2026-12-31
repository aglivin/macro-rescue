# Architecture

[![Architecture](diagrams/architecture.svg)](diagrams/architecture.svg?raw=true)

| Part | Path | Task |
|---|---|---|
| Old workbook | [`legacy/`](../legacy/) | VBA macro, source and stored result |
| Reader | [`reader/`](../src/macro_rescue/reader/) | extracts code, calls, sheets and constants, builds the rule catalogue |
| Engine | [`engine/`](../src/macro_rescue/engine/) | rules in plain Python, settings in [`rules.yaml`](../src/macro_rescue/engine/rules.yaml) |
| Brands | [`brands/`](../src/macro_rescue/brands/) | dictionary, fuzzy score, optional model for unclear texts |
| Report | [`report/`](../src/macro_rescue/report/) | Excel report, comparison, site data, folder watcher |
| Model client | [`llm/`](../src/macro_rescue/llm/) | Azure OpenAI with Entra login, or recorded answers |
| Microsoft layer | [`microsoft/`](../microsoft/) | Azure Function, Power Automate flow, Copilot agent |
| Demo | [`site/`](../site/) | static page that runs the engine in the browser |

## Two profiles

- `legacy` repeats the macro, mistakes included.
- `corrected` switches on the fixes R01, R03, R08 and R11 and the new brand recognition M01.

[![Proof](diagrams/proof.svg)](diagrams/proof.svg?raw=true)

## Rebuild the diagrams

Edit a file in [`diagrams/specs/`](diagrams/specs/), then run `python3 docs/diagrams/build.py`.
