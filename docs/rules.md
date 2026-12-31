# Who decides what

[![Language model guard](diagrams/llm-guard.svg)](diagrams/llm-guard.svg?raw=true)

| Question | Decided by | Check |
|---|---|---|
| Amounts, tolerances, status | rules in code | [`engine/`](../src/macro_rescue/engine/), golden test |
| Clear brand spelling | dictionary and fuzzy score | [`brands/`](../src/macro_rescue/brands/) |
| Unclear brand spelling | language model | quote must be in the text and show the brand, brand must be in the list, else review; the report lists each decision in the sheet `Vom Modell entschieden` |
| Name and explanation of a macro rule | language model | quoted code must exist in the module |
| Keep, fix or remove a rule | person | recorded in the catalogue |
| Is a finding a real error | person | the finding names file, sheet and row |

The model answers in a fixed schema. If it is offline or the answer is invalid, the run finishes and the texts go to review.

## Rules of the macro

| Id | Rule | Kind |
|---|---|---|
| R01 | Calendar week starts on Sunday | mistake |
| R02 | Brand comes from a hidden list, first hit wins | rule |
| R03 | `BRENNHOF` counts as Brenhof | mistake |
| R04 | Tolerance 5 % for TV and radio, 10 % else | rule |
| R05 | Plan net is gross after discount minus 15 % commission | rule |
| R06 | Werbeabgabe 5 %, Online exempt | rule |
| R07 | Tracked gross times 0.62 | open question |
| R08 | Only `storniert` cancels an order | mistake |
| R09 | Amounts below 50 are ignored | rule |
| R10 | The colour is the status | rule |
| R11 | An unreadable amount keeps the previous value | mistake |
| R12 | Kestrin is skipped before week 36 | open question |
| R13 | The list of finished cells follows the colour | rule |
| R14 | Half-to-even rounding | rule |
| R15 | `Modul3` is an old version and is never called | dead code |

Lines and quotes: [`legacy/TRUTH.yaml`](../legacy/TRUTH.yaml). Effects: [`legacy/rule_effect.csv`](../legacy/rule_effect.csv).
The reader does not see that file. It is only used to score the reader.
