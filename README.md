<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <img src="docs/assets/banner-light.svg" alt="macro-rescue: Your macro still knows how the process works. We read it, prove it, and replace it." width="100%">
</picture>

[![ci](https://github.com/aglivin/macro-rescue/actions/workflows/ci.yml/badge.svg)](https://github.com/aglivin/macro-rescue/actions/workflows/ci.yml)
[![legacy macro run](https://github.com/aglivin/macro-rescue/actions/workflows/legacy.yml/badge.svg)](https://github.com/aglivin/macro-rescue/actions/workflows/legacy.yml)
![licence: MIT](https://img.shields.io/badge/licence-MIT-0a5a66)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-0a5a66)

A controller at a retailer checked the advertising of the private-label brands with one Excel macro.
The person left and nothing is written down.
This repository reads the macro, proves what it does, fixes its mistakes and hands the process to colleagues.
All data is synthetic and all brands are invented.

**[Live demo](https://aglivin.github.io/macro-rescue/)** · **[Deutsch](README.de.md)**

**5 minute tour:** 1 [old macro](legacy/src/Modul2.bas) → 2 [proof test](tests/engine/test_golden.py) → 3 [rules](src/macro_rescue/engine/rules.yaml) → 4 [findings code](src/macro_rescue/engine/findings.py) → 5 [Microsoft layer](microsoft/README.md) → 6 [runbook](docs/runbook.md)

[![From the old workbook to findings](docs/diagrams/architecture.svg)](docs/diagrams/architecture.svg?raw=true)

Click the diagram, then click a box to open the code.

[![The demo site: problem, macro, proof, result and a live run](docs/assets/demo.gif)](https://aglivin.github.io/macro-rescue/)

## The problem

- The workbook compares media plan, orders, agency report and tracking.
- The only result is a cell colour.
- The rules live in VBA code and in a hidden sheet.
- Nobody can say whether the numbers are right.

## What goes in, what comes out

In: five files for one quarter.

| File | What it is |
|---|---|
| `mediaplan.xlsx` | The advertising that was planned, by brand, media type and calendar week. |
| `auftraege.csv` | The orders for that advertising, each with amount and status. |
| `agentur_report.xlsx` | What the agency reports for each brand, media type and week. |
| `werbetracking.csv` | The ads that a tracking service saw, with ad text and gross value. |
| `online_sujets.csv` | The online ads that were seen, with ad text and landing page. |

Out:

- **An Excel report.** The main sheets (names are German):
  - `Übersicht`: the key counts and a traffic light per brand, media type and week.
  - `Auffälligkeiten`: the findings, sorted by severity. Each finding names the source file, row and, for Excel files, the sheet.
  - `Marken prüfen`: ad texts that a person must assign to a brand.
  - `Nicht zugeordnet`: rows that are not counted because of their week, brand or medium, with the reason.
- **A Teams message** with the number of findings, the number of rows not assigned and a link to the report.
- **A mail to the owner** with the reason, when a step of the flow fails.

The Teams message and the mail belong to the Power Automate flow. The local run writes only the report.

## What it changes

Four corrected mistakes and one improved method. Each one has a switch, so you see its effect alone.

**The old macro sets <!-- n:quality_macro -->109<!-- /n --> of <!-- n:quality_cells -->1,344<!-- /n --> traffic lights wrong. In the new process <!-- n:quality_new -->8<!-- /n --> are left. The texts behind them are all on the review list.**
Wrong means: with the right brand in every text and without the four mistakes, the colour would be different. The right brand is known because the data is synthetic.
The reference uses the same rules and tolerances. It does not test whether those rules are right.

| Change | What goes wrong in the macro | Cells that change in the macro itself | Cells that change in the new engine |
|---|---|---|---|
| [R01](legacy/src/Modul1.bas) | A Sunday spot lands in the next calendar week | <!-- n:macro_R01 -->60<!-- /n --> | <!-- n:fix_R01 -->51<!-- /n --> |
| [R03](legacy/src/Modul2.bas) | The foreign advertiser "Brennhofer" counts as the brand Brenhof | <!-- n:macro_R03 -->23<!-- /n --> | <!-- n:fix_R03 -->16<!-- /n --> |
| [R08](legacy/src/Modul1.bas) | Orders marked `Storno` still count | <!-- n:macro_R08 -->12<!-- /n --> | <!-- n:fix_R08 -->9<!-- /n --> |
| [R11](legacy/src/Modul1.bas) | An unreadable amount takes the value of the row above | <!-- n:macro_R11 -->12<!-- /n --> | <!-- n:fix_R11 -->11<!-- /n --> |
| [M01](src/macro_rescue/brands/) | Improved method, not a mistake: other spellings of a brand are not found | – | <!-- n:fix_M01 -->35<!-- /n --> |

- "In the macro itself": the line is changed in the VBA and the macro runs again. Both quarters.
- "In the new engine": cells that change for this one reason only. M01 is the new brand recognition and replaces the fixed list of the macro.
- Cells with more than one reason: <!-- n:fix_overlap -->11<!-- /n -->.

## Proof

The new engine first repeats the macro exactly, mistakes included.

- 2026-Q3: <!-- n:golden_q3 -->672<!-- /n --> of <!-- n:golden_q3 -->672<!-- /n --> cells are identical.
- 2026-Q4: <!-- n:golden_q4 -->672<!-- /n --> of <!-- n:golden_q4 -->672<!-- /n --> cells are identical.
- The expected result comes from the macro itself. It was executed in **LibreOffice** (26.8 on macOS, 26.2 on Ubuntu in CI), **not in Microsoft Excel**.
- When the macro, the data, the brand recognition or the engine change, CI also creates a quarter from a new random seed, executes the real macro and compares every cell: [test](tests/legacy/test_random_quarter.py).

## Results

| Result | Value | Repeat it with |
|---|---|---|
| Cells identical to the macro, per quarter | <!-- n:golden_q4 -->672<!-- /n --> | `uv run pytest -q tests/engine/test_golden.py` |
| Wrong traffic lights: macro / new process | <!-- n:quality_macro -->109<!-- /n --> / <!-- n:quality_new -->8<!-- /n --> of <!-- n:quality_cells -->1,344<!-- /n --> | `uv run pytest -q tests/report/test_quality.py` |
| Cells changed by the four corrections and the new method | <!-- n:changed -->133<!-- /n --> of <!-- n:compared -->1,344<!-- /n --> | `uv run macro-rescue compare data/2026-Q3 data/2026-Q4` |
| Brand texts, macro: precision / recall | <!-- n:macro_precision -->98.4<!-- /n --> % / <!-- n:macro_recall -->97.9<!-- /n --> % | `uv run macro-rescue evaluate data/2026-Q4` |
| Brand texts, dictionary and fuzzy | <!-- n:dictionary_precision -->100.0<!-- /n --> % / <!-- n:dictionary_recall -->99.5<!-- /n --> % | same command |
| Brand texts, plus language model | <!-- n:llm_precision -->100.0<!-- /n --> % / <!-- n:llm_recall -->99.6<!-- /n --> % | same command |
| Rules proposed by the model / judged correctly | <!-- n:reader_proposed -->12<!-- /n --> / <!-- n:reader_found -->10<!-- /n --> of <!-- n:reader_rules_in_truth -->15<!-- /n -->, <!-- n:reader_false_alarms -->3<!-- /n --> false alarms. Judged correctly over <!-- n:reader_runs -->3<!-- /n --> runs: <!-- n:reader_found_min -->9<!-- /n --> to <!-- n:reader_found_max -->12<!-- /n --> | stored in `docs/reader-score.json` |
| Findings in 2026-Q4 (high severity) | <!-- n:findings_q4 -->50<!-- /n --> (<!-- n:findings_q4_high -->10<!-- /n -->) | `uv run macro-rescue run data/2026-Q4` |

Model: <!-- n:model -->gpt-5.4-mini<!-- /n -->, Azure OpenAI in the EU data zone, answers recorded on <!-- n:recorded_on -->2026-12-31<!-- /n -->. CI replays them offline.

## How it works

Click a diagram, then click a box to open the code.

### The proof

[![Proof](docs/diagrams/proof.svg)](docs/diagrams/proof.svg?raw=true)

## Try it in 2 minutes

You need [uv](https://docs.astral.sh/uv/). No Azure account is needed.

```shell
git clone https://github.com/aglivin/macro-rescue && cd macro-rescue
uv sync
uv run macro-rescue run data/2026-Q4
mkdir -p inbox && cp -r data/2026-Q4 inbox/
uv run macro-rescue watch inbox --out outbox --once
```

Open the Excel report in `outbox`. Without `--once` the program waits for new files.

[![Excel report with the findings of a quarter](docs/assets/report.png)](docs/assets/report.png?raw=true)

For a live demo on a Mac:

```shell
./demo.sh
./demo.sh watch
```

- `./demo.sh` starts the site on a free port and opens the browser.
- `./demo.sh watch` opens an empty inbox and outbox. Copy the five files of `data/2026-Q4` into the inbox and the report appears.

## How it runs in Power Automate

[![Microsoft](docs/diagrams/microsoft.svg)](docs/diagrams/microsoft.svg?raw=true)

1. A new file with one of the five names arrives in a quarter folder in SharePoint, for example `2026-Q4`. This starts the flow.
2. The flow waits one minute, so that parallel uploads can finish.
3. It checks that all five files are there. Only the run of the last file goes on.
4. It reads the files and calls the Azure Function.
5. It saves the Excel report in the report folder in SharePoint.
6. It posts the Teams message.
7. If a step fails or takes too long, it sends the mail to the owner and marks the run as failed.

The calculation sits in the function and not in the flow, because there it is code that automated tests can check.
A Copilot agent explains the findings.

The Power Automate flow is a **definition to rebuild by hand**, not a file to import. It was rebuilt by hand in a Microsoft 365 tenant and ran there with the demo data, see [results](microsoft/README.md#tested-and-not-tested): [guide in German](microsoft/power-automate/README.md).
The Copilot agent is an **app package** that was **not uploaded to a tenant**.
The same flow **ran in Azure as a Logic App**, with a storage account and a text file in place of SharePoint and Teams: [microsoft/logic-app](microsoft/logic-app/README.md).
Licences and limits: [microsoft/README.md](microsoft/README.md).

## What the language model may and may not do

[![Language model guard](docs/diagrams/llm-guard.svg)](docs/diagrams/llm-guard.svg?raw=true)

| May | May not |
|---|---|
| Name and explain a rule it can quote | Calculate or decide an amount |
| Decide an unclear brand spelling and quote it | Add a rule without a matching code line |
| | Close a finding or an open question |

A quote that does not show the brand is rejected and the text goes to a person.
The report lists every text the model decided in the sheet `Vom Modell entschieden`.

Details: [docs/rules.md](docs/rules.md).

## Known limits

- The macro ran in LibreOffice, not in Excel.
- The data is synthetic. Real data will show cases that are not covered here.
- The factor 0.62 and the Kestrin exception have no known reason. A person must decide.
- The Power Automate flow ran in one tenant with one user, not in production. The Copilot agent was not uploaded. The flow, the function and the Logic App were tested with synthetic data only.

More: [docs/limits.md](docs/limits.md).

## Repository map

| Path | Content |
|---|---|
| [`legacy/`](legacy/) | the old workbook, its VBA source and the stored macro result |
| [`data/`](data/) | two quarters of synthetic input files |
| [`src/macro_rescue/reader/`](src/macro_rescue/reader/) | reads the VBA and builds the rule catalogue |
| [`src/macro_rescue/engine/`](src/macro_rescue/engine/) | the rules in plain Python and `rules.yaml` |
| [`src/macro_rescue/brands/`](src/macro_rescue/brands/) | brand recognition |
| [`src/macro_rescue/report/`](src/macro_rescue/report/) | Excel report, comparison, site data, folder watcher |
| [`microsoft/`](microsoft/) | function, flow, Copilot agent |
| [`infra/`](infra/) | Bicep templates |
| [`site/`](site/) | the live demo |
| [`tests/`](tests/) | tests |

| Document | For |
|---|---|
| [architecture](docs/architecture.md) | how the parts fit |
| [method](docs/method.md) | taking over another macro |
| [rules](docs/rules.md) | what code, model and person decide |
| [runbook](docs/runbook.md) | colleagues who operate the process |
| [testing](docs/testing.md) | what is checked |
| [limits](docs/limits.md) | risks |
| [decisions](docs/decisions.md) | choices and rejected alternatives |
| [handover](docs/handover.md) | checklist |
