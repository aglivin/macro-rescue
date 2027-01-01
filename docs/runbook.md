# Runbook for the colleagues

## Every month

1. Collect the five files of the current quarter. Use exactly these names: `mediaplan.xlsx`, `auftraege.csv`, `werbetracking.csv`, `agentur_report.xlsx`, `online_sujets.csv`.
2. Put them into the folder of the quarter, for example `2026-Q4`. To replace a file in SharePoint, delete it and upload it again.
3. Wait for the Teams message, or for the report in the folder `outbox` on a PC.
4. Open the sheet `Auffälligkeiten`. Start with severity `hoch`. Open the source row of each finding.
5. Open the sheet `Marken prüfen` and decide the unclear texts. Check the sheet `Vom Modell entschieden`: it lists every text the language model decided, with its quote.
6. Open the sheet `Nicht zugeordnet`. These rows are not counted. Correct them in the source.
7. Open the sheet `Offene Fragen` and write down answers from the business.

On a PC: `uv run macro-rescue watch inbox --out outbox`. Setup of the flow: [guide in German](../microsoft/power-automate/README.md). Flow in Azure with a storage account: [guide](../microsoft/logic-app/README.md). There the message and the error are text files in `berichte`, and a file can be replaced without deleting it first.

## What stops a run

These errors stop the run for the quarter. No report is written, there is no half result.

| Message | Meaning | What to do |
|---|---|---|
| `Es fehlen Dateien: …` | a file is missing or has another name | add it with the exact name |
| `Die Datei ist keine lesbare Excel-Datei` | the workbook is damaged or has another format | open it in Excel, save it again as `.xlsx` |
| `Das Blatt „…“ fehlt` | a sheet was renamed | name it `Mediaplan` or `Report` again |
| `Spalte „…“ fehlt in Zeile …` | a column was renamed | restore the column name in the header row |
| `Spalte „…“ kommt mehrfach vor` | a column name is there twice | rename or delete the wrong column |
| `Die Zeile hat zu viele Spalten` | often a semicolon inside a text of a CSV file | correct the named row |
| `Die Datei enthält keine Datenzeilen` | the file has only a header; allowed only for `online_sujets.csv` | export the file again |
| `Im Titel fehlt das Quartal` | neither the title of the media plan nor the folder names a quarter | write the quarter, for example `2026-Q4`, above the header |
| `Der Titel nennt …, geprüft wird aber …` | the media plan belongs to another quarter than the folder | use the right file or folder |
| `Die Prüfung ist fehlgeschlagen` | program error | do not edit files, tell the owner |

On a PC, `watch` waits while files are missing and goes on with the other quarters after an error. `watch --once` ends with an exit code other than 0 when a quarter failed.

## What does not stop a run

The report is written. The row is not counted and is listed in the sheet `Nicht zugeordnet` with file, row and reason.

| Reason | What to do |
|---|---|
| `„…“ ist keine Kalenderwoche` or `ist kein Datum` | correct the value in the source |
| `Marke „…“ ist nicht bekannt` or `Mediengattung „…“ ist nicht bekannt` | check the spelling; a new brand needs a change by the owner |
| `KW … liegt nicht in …` or a date that `liegt nicht in …` | a row of another quarter; nothing to do if the file covers more than one quarter |
| `Online wird nach Sujets gezählt, nicht nach Euro` | an online row in `werbetracking.csv`; online belongs in `online_sujets.csv` |

An amount that is not readable does not stop the run either. It is a finding of the type `Betrag unlesbar` in the sheet `Auffälligkeiten`.

After a correction, upload the files again. A new report is written.

## Who decides

| Topic | Who |
|---|---|
| Is a finding a mistake, ask the agency | controlling colleague |
| New brand, new tolerance, open rules | head of controlling |
| Function, flow, access, licences | IT |
| Change of code | the person who maintains the repository |
