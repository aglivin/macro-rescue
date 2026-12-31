# Runbook for the colleagues

## Every month

1. Collect the five files of the current quarter. Use exactly these names: `mediaplan.xlsx`, `auftraege.csv`, `werbetracking.csv`, `agentur_report.xlsx`, `online_sujets.csv`.
2. Put them into the folder of the quarter, for example `2026-Q4`. To replace a file in SharePoint, delete it and upload it again.
3. Wait for the Teams message, or for the report in the folder `outbox` on a PC.
4. Open the sheet `Auffälligkeiten`. Start with severity `hoch`. Open the source row of each finding.
5. Open the sheet `Marken prüfen` and decide the unclear texts.
6. Open the sheet `Offene Fragen` and write down answers from the business.

On a PC: `uv run macro-rescue watch inbox --out outbox`. Setup of the flow: [guide in German](../microsoft/power-automate/README.md).

## Error messages

| Message | Meaning | What to do |
|---|---|---|
| `Es fehlen Dateien: …` | a file is missing or has another name | add it with the exact name |
| `Spalte „…“ fehlt in Zeile …` | a column was renamed | restore the column name in the header row |
| `Das Blatt „…“ fehlt` | a sheet was renamed | name it `Mediaplan` or `Report` again |
| `„…“ ist keine Kalenderwoche` or `ist kein Datum` | wrong value in that row | correct the row in the source, upload again |
| `„…“ ist nicht bekannt` | unknown brand or media type | check the spelling; a new brand needs a change by the owner |
| `KW … liegt nicht in …` | a row of another quarter | move or delete the row |
| `Im Titel fehlt das Quartal` | title of the media plan | write the quarter, for example `2026-Q4`, above the header |
| `Die Prüfung ist fehlgeschlagen` | program error | do not edit files, tell the owner |

No report is written after an error. There is no half result.

## Who decides

| Topic | Who |
|---|---|
| Is a finding a mistake, ask the agency | controlling colleague |
| New brand, new tolerance, open rules | head of controlling |
| Function, flow, access, licences | IT |
| Change of code | the person who maintains the repository |
