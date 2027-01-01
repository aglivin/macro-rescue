# Known limits

| Limit | Risk | Before production |
|---|---|---|
| Macro executed in LibreOffice, not Excel | Excel can behave differently in detail | run the macro once in Excel and compare with `legacy/golden/` |
| Synthetic data | real files have other spellings and errors | run two real quarters next to the old process |
| Factor 0.62 and Kestrin rule unexplained | tracking comparison can be wrong | the business decides and records the reason |
| Brand recognition is not perfect | a spot counts for the wrong brand or none | review the sheets `Marken prüfen` and `Vom Modell entschieden`, extend the dictionary |
| Reader uses a language model | it can miss or misread a rule | a person reviews the catalogue against the code |
| Flow and Copilot agent not imported into a tenant; SharePoint, Teams and Power Automate not connected | setup can fail or look different | import in a test environment first |
| The flow ran only as a [Logic App in Azure](../microsoft/logic-app/README.md), with a storage account and text files | SharePoint and Teams steps are still unproven | test these steps in a tenant |
| Function tested in Azure with synthetic data only | real files are larger and have other errors | send two real quarters and compare with the local run |
| The model can answer differently for the same text | the same quarter can show 50 or 51 findings, because the model sometimes answers `keine` for one text. The program rejects that answer and gives the text to a person | decide the texts in the sheet `Marken prüfen`, add clear spellings to the dictionary |
| Values hidden under merged cells are ignored | rows that lose their brand or week this way are not counted | check the sheet `Nicht zugeordnet`, remove merged cells from the data rows |
| Copilot agent searches large sheets partly | it can miss rows | the sheet `Auffälligkeiten` is the full list |
| One shared function key | a leaked key gives access | Entra authentication in front of the function |
| Input is limited: 20 MB per call, 20 MB unpacked in total, 20,000 rows and 100 columns per table, about 70,000 filled cells and 200 sheets per workbook, 255 characters per number format, 500 characters per spot or ad text | larger files are refused with a message, there is no half result | split the input, or raise the limits together with the instance memory |
