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

### "We have Copilot Pro"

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
The build needs `site/data/rules.json`, which `macro-rescue export-site` writes. Role assignments can take some minutes: repeat the last command if storage access is denied.

Check it:

```shell
KEY=$(az functionapp keys list --subscription "$SUBSCRIPTION" --resource-group "$GROUP" \
  --name "$APP" --query functionKeys.default --output tsv)
curl --fail --header "x-functions-key: $KEY" "https://$APP.azurewebsites.net/api/health"
```

What the template sets:

- No shared keys on the storage account. Host storage, deployment package, logs and model use the system-assigned identity.
- HTTPS only, FTP and basic publishing logins off.
- At most 2 instances, no always-ready instance, log intake capped at 0.1 GB per day.

What the function does:

- It accepts exactly five file names, 20 MB per call, and checks that each file is readable.
- An error is a short German message with a code. It contains no path and no traceback. There is no half result.
- Files live in a temporary folder during the call and are deleted after it.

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

| Part | Tested | Not tested |
|---|---|---|
| Function | request checks, German errors, size limits, response against the OpenAPI file | in Azure and in the local Functions host |
| Bicep | `az bicep build` and `az bicep lint` | deployment |
| Flow | structure and references; official Logic Apps schema, with connector steps translated because that schema does not know the Power Automate type `OpenApiConnection` | in a Power Automate environment |
| Agent | manifests against the official schemas v1.9, v2.4 and v1.31, OpenAPI file against the 3.0 schema | answers and upload |

**No tenant import was done.** The flow has never run and the agent has never answered a question. The German menu names in the guide can differ from your version.
