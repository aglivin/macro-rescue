# Take over an undocumented macro in six steps

The time boxes are planning values for a workbook of this size. They are not measurements.
If a box runs out, stop and tell the owner what is still unknown.

| Step | Time box | Do | Done when |
|---|---|---|---|
| 1. Secure and list | half a day | Copy the workbook. List sheets (also hidden ones), modules, buttons, inputs and outputs. Ask who uses the result. | Every input file and every output is named. |
| 2. Freeze the result | 1 day | Run the macro on a copy with a known period. Store every output cell, colours included. Run it twice. | Two runs give the same stored result. |
| 3. Read the rules | 1 day | Turn the code into a rule catalogue: rule, module, lines, quoted code. Mark dead code. Mark numbers nobody can explain. | Every rule quotes code that exists on those lines. |
| 4. Rebuild until identical | 2 days | Write the rules in tested code, mistakes included. Compare cell by cell. | Zero differences. A second period, not used before, also has zero. |
| 5. Decide | half a day | Show each suspected mistake with the cells it changes. The business decides: keep, fix or leave open. | Each mistake and question has a decision and a name. |
| 6. Hand over | 1 day | Set up the automatic run, the runbook and the [checklist](handover.md). Let a colleague run it alone. | The colleague produced a report without help. |

## Reuse with another macro

- Keep steps 2 and 4. They are the proof. Without a stored result you only have an opinion.
- Check each rule: change it in a copy of the macro and count the cells that change, as [`legacy/prove_rules.py`](../legacy/prove_rules.py) does.
- Run the macro in the program the business uses, if you can. Here it ran in LibreOffice.
