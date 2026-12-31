# Known limits

| Limit | Risk | Before production |
|---|---|---|
| Macro executed in LibreOffice, not Excel | Excel can behave differently in detail | run the macro once in Excel and compare with `legacy/golden/` |
| Synthetic data | real files have other spellings and errors | run two real quarters next to the old process |
| Factor 0.62 and Kestrin rule unexplained | tracking comparison can be wrong | the business decides and records the reason |
| Brand recognition is not perfect | a spot counts for the wrong brand or none | review the sheets `Marken prüfen` and `Vom Modell entschieden`, extend the dictionary |
| Reader uses a language model | it can miss or misread a rule | a person reviews the catalogue against the code |
| Flow and Copilot agent not imported into a tenant | setup can fail or look different | import in a test environment first |
| Function tested in Azure with synthetic data only | real files are larger and have other errors | send two real quarters and compare with the local run |
| The model can answer differently for the same text | one finding more or less | review the brand texts, add clear spellings to the dictionary |
| Copilot agent searches large sheets partly | it can miss rows | the sheet `Auffälligkeiten` is the full list |
| One shared function key | a leaked key gives access | Entra authentication in front of the function |
| Function accepts 20 MB per call | large files are refused | split the input or raise the limit |
