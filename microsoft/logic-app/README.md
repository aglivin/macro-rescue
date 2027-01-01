# The flow runs in Azure

This is the quarterly check as an Azure Logic App. It stands in for Power Automate: both use the same workflow language, and the steps have the same names as in [`flow.json`](../power-automate/flow.json) where the work is the same.

**It really ran.** On 1 January 2027 it was deployed in Sweden Central and tested with the demo quarters, see [results](#results).
**This Logic App is not connected to SharePoint, Teams or Power Automate.** The Power Automate flow was [run separately](../README.md#power-automate-in-a-tenant). A storage account takes the place of SharePoint, a text file takes the place of the Teams message and of the error mail.

```text
eingang/2026-Q4/  ->  Event Grid  ->  Logic App  ->  Azure Function  ->  berichte/<report>.xlsx
                                                                         berichte/<report>.txt
```

| File | Content |
|---|---|
| [`workflow.json`](workflow.json) | the steps |
| [`../../infra/logic-app.bicep`](../../infra/logic-app.bicep) | storage account, Event Grid, connection, Logic App, access rights |
| [`demo_flow.py`](demo_flow.py) | uploads a quarter, waits, downloads report and message, prints each step with its time |

## Show it

```shell
az login
uv run python microsoft/logic-app/demo_flow.py --subscription "<your subscription>"
```

The quarter is `data/2026-Q4`, another folder can be given as the first argument. Report and message are saved in `outbox`.

In the [Azure portal](https://portal.azure.com), resource group `rg-macro-rescue`:

1. Storage account `stflow…` > **Containers** > `eingang` > `2026-Q4`: the five input files. Uploading them here starts the flow too.
2. Logic App `logic-macro-rescue-…` > **Run history**: each run with its steps. Open `Bericht_anfordern`: the inputs are hidden, because the function key is in them.
3. Container `berichte`: the Excel report and the message next to it.

Each uploaded file starts a run, so a quarter shows five runs. Only the run of the last file writes a report. The others stop at `Quartal_vollstaendig`.

## Deploy

The function must exist, see [the guide](../README.md#deploy-the-function). The login needs the right to create role assignments.

```shell
export SUBSCRIPTION="<your subscription>"
az provider register --subscription "$SUBSCRIPTION" --namespace Microsoft.Logic --wait
az provider register --subscription "$SUBSCRIPTION" --namespace Microsoft.EventGrid --wait
az deployment group create --subscription "$SUBSCRIPTION" \
  --resource-group rg-macro-rescue --name macro-rescue-flow \
  --template-file infra/logic-app.bicep \
  --parameters principalId="$(az ad signed-in-user show --query id --output tsv)"
```

Keep the deployment name: `demo_flow.py` reads the addresses from it. `principalId` is the person who may upload files and open reports. New access rights can take some minutes.

After you renew the function key, run the same command again. The template reads the key from the function. It is never on your computer.

## How it works

- **No polling.** Event Grid calls the Logic App when one of the five file names arrives.
- **One report per state.** After 10 seconds the run lists the folder. It goes on only if all five files are there and its own file is the newest. Then it creates a marker file `berichte/_stand/<quarter>/<version>.txt`, which can be created only once.
- **Duplicates.** Event Grid delivers [at least once and in any order](https://learn.microsoft.com/en-us/azure/event-grid/delivery-and-retry). The second run for the same state finds the marker and ends without a message. In this case the portal shows a failed step inside a successful run.
- **No limit on parallel runs.** Azure refuses a concurrency limit on this trigger, because the flow answers Event Grid at once. The marker does that job.
- **Errors.** A file `berichte/FEHLER_<quarter>_<time>.txt` names the reason, and the run ends as failed. There is no automatic second try: upload one file again.
- **Bytes stay bytes.** The CSV files have different encodings. The HTTP action turns a `text/csv` file into text and damages umlauts, so the files are read with the blob connector.
- **Cleanup.** Files are deleted 30 days after the last change, in both containers.

## Access

| Who | Right |
|---|---|
| Logic App (managed identity) | read `eingang`, write `berichte` |
| You | read and write both containers |
| Event Grid | calls the Logic App with a signed address. Whoever has this address can start a run, but a run only reads files that are already in `eingang` |

The storage account has no shared keys and no public access. The function key is a secure parameter and the inputs of `Bericht_anfordern` are hidden. People with the right to edit the Logic App can still get at the key.

## Results

1 January 2027, `data/2026-Q4` and `data/2026-Q3`:

| Case | Result |
|---|---|
| Five files into an empty folder | one report and one message, 50 findings, the same as three direct calls of the function |
| Time from the last upload to report and message | 14 to 22 seconds, 10 of them are the planned wait |
| Four files | four runs, no report |
| Damaged `mediaplan.xlsx` | `FEHLER` text with the file name and the reason, no report |
| Corrected file uploaded | one new report |
| Five files replaced in the same second | one new report |
| The same event sent twice | second run ends, no second report |
| Search in all runs, steps, loop rounds and trigger data, in the definition and in the deployment record | function key not found |

The number of findings can be 51, see [the note on the model](../README.md#tested-and-not-tested).

Not tested: more than one person uploading at the same time, files near the size limit, an outage of Event Grid.

## Cost

One quarter is about 80 steps. Five of them use the blob connector, all others are built in.

| Item | Price, Sweden Central, 1 January 2027 | One quarter per month |
|---|---|---|
| Built-in steps | the first 4,000 per month and subscription are free, then USD 0.000025 | USD 0 |
| Blob connector | USD 0.000125 per step | below USD 0.001 |
| Event Grid | the first 100,000 operations per month are free, then USD 0.06 per 100,000 | USD 0 |
| Run history | USD 0.12 per GB and month | below USD 0.001 |
| Storage | see [the function](../README.md#cost) | below EUR 0.01 |

Together **below EUR 0.01 per month**. 100 quarters per month would cost about USD 0.15. The function and the model are extra, see [their cost](../README.md#cost).
Source: [Azure retail prices API](https://prices.azure.com/api/retail/prices) and [how Logic Apps is metered](https://learn.microsoft.com/en-us/azure/logic-apps/logic-apps-pricing). Taxes are not included.

## Remove

This removes only the flow. The function and the model stay. All uploaded files and reports are deleted. The command was not run yet: check the list before you pipe it.

```shell
GROUP=rg-macro-rescue
az resource list --subscription "$SUBSCRIPTION" --resource-group "$GROUP" --output tsv \
  --query "[?starts_with(name, 'evgt-macro') || starts_with(name, 'logic-macro') || starts_with(name, 'azureblob-macro') || starts_with(name, 'stflow')].id" |
  xargs -n 1 az resource delete --ids
```
