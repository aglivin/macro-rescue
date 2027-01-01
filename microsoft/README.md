# The process on the Microsoft stack

The same engine that reproduces and fixes the macro runs here behind three Microsoft products.

```text
SharePoint folder -> Power Automate -> Azure Function -> Excel report in SharePoint -> Teams message
                                                                    |
                                               Copilot agent explains the report
```

| Folder | Content |
|---|---|
| [`function/`](function/) | `POST /api/reconcile` and `GET /api/health`, Python v2 programming model |
| [`power-automate/`](power-automate/) | flow definition and a click-by-click guide in German |
| [`logic-app/`](logic-app/) | the same flow as an Azure Logic App, **deployed and tested**, without SharePoint and Teams |
| [`copilot-agent/`](copilot-agent/) | Microsoft 365 app package with a declarative agent (schema v1.9) |
| [`../infra/function.bicep`](../infra/function.bicep) | the Azure resources of the function |

Only the function calculates. The agent explains and cites file, sheet and row.

## Which licence for which step

Checked on 31 December 2026. Licence terms change: confirm them before you buy.

| Step | What you need | Source |
|---|---|---|
| Files, report, Teams message, error mail | A Microsoft 365 plan with SharePoint, Teams and Outlook. All three connectors are standard, and flows with standard connectors run on the Microsoft 365 licence | [standard connectors](https://learn.microsoft.com/en-us/connectors/connector-reference/connector-reference-standard-connectors), [Outlook connector](https://learn.microsoft.com/en-us/connectors/office365/), [licensing FAQ](https://learn.microsoft.com/en-us/power-platform/admin/power-automate-licensing/faqs) |
| Flow calls the function (HTTP action) | **Power Automate Premium** for the flow owner, or a **Power Automate Process** licence on the flow. The licence in Microsoft 365 does not cover HTTP actions. People who trigger the flow and get a personal result from it can need a licence too (multiplexing) | [HTTP actions need Premium](https://learn.microsoft.com/en-us/power-automate/assign-user-license-service-principal-flow), [who needs it](https://learn.microsoft.com/en-us/power-platform/admin/power-automate-licensing/faqs), [licence types](https://learn.microsoft.com/en-us/power-platform/admin/power-automate-licensing/types) |
| Azure Function | An Azure subscription. Flex Consumption bills execution time only when no instance is always ready. Storage and logs cost extra by use | [Flex Consumption billing](https://learn.microsoft.com/en-us/azure/azure-functions/flex-consumption-plan) |
| Model for unclear brand texts (optional) | Azure OpenAI, pay per token | [infra notes](../infra/README.md) |
| Agent reads the reports in SharePoint | **Microsoft 365 Copilot** (add-on, Copilot Business or Microsoft 365 E7) for each user, **or** pay-as-you-go billing with Copilot Credits in the tenant. Copilot Chat without billing cannot read SharePoint data | [agent capabilities and licensing](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/prerequisites#agent-capabilities-and-licensing-models), [licence options](https://learn.microsoft.com/en-us/copilot/plan/copilot-license-options) |
| Upload the agent | No extra licence. An administrator must allow custom app upload | [prerequisites](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/prerequisites) |

### Copilot Pro

**Copilot Pro is not sold any more.** Microsoft announced this in October 2025 and named [Microsoft 365 Premium](https://www.microsoft.com/en-us/copilot/blog/2025/10/01/meet-microsoft-365-premium-your-ai-and-productivity-powerhouse/) as the successor. Both are plans for private Microsoft accounts.

For this process the fitting product is **Microsoft 365 Copilot** on the work account, or pay-as-you-go. For small and medium businesses there is **Microsoft 365 Copilot Business**.

Not verified:

- The date when support for existing Copilot Pro subscriptions ended. We found 1 August 2026 only second-hand.
- Whether an organisation agent opens with Microsoft 365 Premium. Microsoft's table of agent licences does not list that plan.
- The limit of 300 users for Copilot Business. We found it only in a community answer.

## Option without Azure

The same check runs on the PC of a colleague. No Azure, no Premium licence and no Copilot licence is needed.

```shell
uv run macro-rescue watch inbox --out outbox
```

Put the five files into `inbox/2026-Q4`. The Excel report appears in `outbox`. The folders can be inside a synced SharePoint library, so the team sees the report there.

The price: the PC must be on, Python and uv must be installed, and nobody gets a Teams message.

## Deploy the function

The login needs the right to create role assignments. Check that the region offers the plan with `az functionapp list-flexconsumption-locations --output table`. The model part needs `infra/openai.bicep` first.

```shell
export SUBSCRIPTION="<your subscription>"
export GROUP=rg-macro-rescue

OPENAI=$(az cognitiveservices account list --subscription "$SUBSCRIPTION" \
  --resource-group "$GROUP" --query "[0].name" --output tsv)

APP=$(az deployment group create --subscription "$SUBSCRIPTION" \
  --resource-group "$GROUP" --name macro-rescue-function \
  --template-file infra/function.bicep \
  --parameters openAiAccountName="$OPENAI" \
  --query properties.outputs.functionName.value --output tsv)

uv run python microsoft/build_function_package.py
az functionapp deployment source config-zip --subscription "$SUBSCRIPTION" \
  --resource-group "$GROUP" --name "$APP" --src dist/function.zip --build-remote true
```

Leave out `openAiAccountName` to run without a model. Unclear brand texts then go to the review list.
The build needs `site/data/rules.json`, which `macro-rescue export-site` writes. Role assignments can take some minutes: repeat the last command if storage access is denied. After a change of the Python version, wait one minute before the last command: the build uses the old version until the app has restarted.

Check it:

```shell
KEY=$(az functionapp keys list --subscription "$SUBSCRIPTION" --resource-group "$GROUP" \
  --name "$APP" --query functionKeys.default --output tsv)
curl --fail --header "x-functions-key: $KEY" "https://$APP.azurewebsites.net/api/health"
```

Send a quarter and save the report:

```shell
export MACRO_RESCUE_FUNCTION_URL="https://$APP.azurewebsites.net"
export MACRO_RESCUE_FUNCTION_KEY="$KEY"
uv run python microsoft/call_function.py data/2026-Q4 --out outbox
```

With both values in an untracked `.env` file: `uv run --env-file .env python microsoft/call_function.py data/2026-Q4`.

What the template sets:

- No shared keys on the storage account. Host storage, deployment package, logs and model use the system-assigned identity.
- HTTPS only, FTP and basic publishing logins off.
- At most 2 instances, no always-ready instance. One instance handles 4 requests at a time. With the Python default of 1, every second call waited up to a minute for a new instance.
- Logs are kept 30 days, intake is capped at 0.1 GB per day.

What the function does:

- It accepts exactly five file names, 20 MB per call, and checks that each file is readable.
- It refuses tables that need too much memory before it reads them: more than 20 MB unpacked in total, 20,000 rows, 100 columns or about 70,000 filled cells per workbook. A cell may have 32,767 characters as in Excel, a spot or ad text 500, a number format 255. A workbook may have 200 sheets. One formatted empty cell in the last Excel row is enough. The message names the file. Values hidden under merged cells are ignored, and rows that lose their brand or week this way are listed in the sheet `Nicht zugeordnet`. The demo quarter has about 0.3 MB and about 1,000 rows in the largest file.
- An error is a short German message with a code. It contains no path and no traceback. There is no half result.
- The model has 60 seconds in total. After that the unclear brand texts go to the review list, no further batch is sent to the model, and the report is still written. This keeps the call below the 2 minutes of the flow.
- Files live in a temporary folder during the call and are deleted after it.

### Cost

Without calls the function costs nothing: no instance runs. What stays:

| Item | Price, Sweden Central, 31 December 2026 | At zero use |
|---|---|---|
| Deployment package in Blob Storage | EUR 0.0168 per GB and month | below EUR 0.01 per month |
| Logs | the first 5 GB per month are free, then EUR 2.73 per GB. The cap allows about 3 GB per month | EUR 0, if no other workspace uses the free amount |
| Azure OpenAI deployment | pay per token | EUR 0 |

Source: [Azure retail prices API](https://prices.azure.com/api/retail/prices). Taxes are not included.

**Worst case.** The model deployment has a limit but no budget. The default limit of 50,000 tokens per minute allows about 72 million tokens per day. At the input price of USD 0.825 per million tokens (data zone, [retail prices API](https://prices.azure.com/api/retail/prices), 31 December 2026) that is about USD 59 per day. Output tokens cost USD 4.95 per million. Normal use is far below this. It can happen when the function key leaks or a caller runs in a loop. To limit it:

- Lower the limit: deploy `infra/openai.bicep` with `capacity=10`. This allows a fifth of the tokens and costs. The value was not tested with the demo, so send one quarter after the change. If the limit is reached, the unclear brand texts go to the review list.
- Create a [budget alert](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-acm-create-budgets) for the resource group. An alert sends a mail, it does not stop the calls.
- Renew the function key if you see calls that you do not know.

### Remove the function

`rg-macro-rescue` also holds the Azure OpenAI account and the Logic App. This removes everything at once:

```shell
az group delete --subscription "$SUBSCRIPTION" --name "$GROUP"
```

The function key is one shared secret. For a stricter setup put Microsoft Entra authentication in front of the app.

## Build the agent package

1. Create an API key registration in the [Teams developer portal](https://dev.teams.microsoft.com/tools) with the function key and the base URL `https://<function>/api`. Copy the registration id. [How it works](https://learn.microsoft.com/en-us/plugins/plugin-authentication-api-key)
2. Build the package:

```shell
uv run python microsoft/copilot-agent/build_package.py \
  --reports-url "https://<tenant>.sharepoint.com/sites/<site>/Shared%20Documents/Werbecontrolling/Berichte" \
  --function-url "https://<function>.azurewebsites.net" \
  --auth-id "<registration id>"
```

3. Upload `dist/werbecontrolling-agent.zip` in Teams: **Apps** > **Manage your apps** > **Upload an app**. Keep the app id and pass it with `--app-id` for updates.

The agent calls only `getHealth`. It does not call `reconcile`: that would mean a language model passes five files as text. Findings come from the finished report in SharePoint.

The agent can miss rows when it searches a large workbook. The sheet `Auffälligkeiten` is the complete list, and the instructions say so.

## Tested and not tested

Tested in Azure on 31 December 2026, region Sweden Central, with `data/2026-Q4`:

| Check | Result |
|---|---|
| `GET /api/health` | 200, 15 rules, model configured |
| `POST /api/reconcile` | 200, 50 or 51 findings (see below), the workbook opens |
| Time, warm | 1.4 to 1.7 seconds in most calls, sometimes 3.5 seconds, model included |
| Time, first call after a deployment | 3.5 seconds |
| Time, first call after 15 minutes without calls | 6.6 seconds (measured once) |
| 4 calls at the same time | all 200, up to 3.1 seconds |
| No key or wrong key | 401 |
| Broken workbook, wrong columns | 422, German message with the file name, no path, no traceback |
| Request of 21 MB | 413 |
| Model access | managed identity only, account keys are disabled |

**The model is not fully stable.** One text (`Brennhof Bergkäse -25 %`) is sometimes not assigned to Brenhof. The model then answers `keine`. The program rejects this answer, because the text also names a Brenhof product, and lists the text in the sheet `Marken prüfen`. The same quarter then shows 51 findings instead of 50. So also decide the texts in `Marken prüfen`, do not only compare the number of findings. This happened in 17 of 48 calls to the function and in 16 of 48 local runs with the same model, so it does not come from the function. The recorded run has 50.

| Part | Tested | Not tested |
|---|---|---|
| Function | the table above, plus unit tests against the OpenAPI file | a real model timeout in Azure (unit test only), load beyond 4 calls |
| Bicep | deployed | other regions |
| Flow | structure and references; official Logic Apps schema, with connector steps translated because that schema does not know the Power Automate type `OpenApiConnection`; [run in a Microsoft 365 tenant](#power-automate-in-a-tenant) with SharePoint, Teams and Outlook | other tenants, more than one user, real files |
| Flow as a Logic App | [in Azure](logic-app/README.md#results) with a storage account and text files | SharePoint, Teams, Outlook |
| Agent | manifests against the official schemas v1.9, v2.4 and v1.31, OpenAPI file against the 3.0 schema | answers and upload |

### Power Automate in a tenant

On 1 January 2027 the flow was rebuilt by hand from [`flow.json`](power-automate/flow.json) in a Microsoft 365 tenant with a Power Automate Premium trial. It ran with the synthetic demo data. The trigger polling was set to 1 minute for the test.

| Test | Result |
|---|---|
| Four files in `Eingang/2026-Q4` | three runs, all succeeded, no message, no report. Every new file starts one run: the first file was uploaded before the flow was switched on, so it started none |
| The fifth file | one run, succeeded in 1 min 18 s, 1 min of it is the planned wait. One report in `Berichte`, one Teams message: 50 Auffälligkeiten, 0 Zeilen nicht zugeordnet, the same number of findings as the local run |
| Five files uploaded together to `2026-Q3`, with an empty workbook as `mediaplan.xlsx` | five runs. Four succeeded without a message. The run of the newest file ended as failed, which is intended (`Lauf_als_Fehler_beenden`), and sent one e-mail with the reason (`mediaplan.xlsx`, sheet `Mediaplan`, columns missing in row 4). No Teams message |

This was one tenant and one user with demo data, not production.

**The Copilot agent package was not uploaded to a tenant.** The agent has never answered a question. The German menu names in the guide can differ from your version.
