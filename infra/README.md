# Azure resources

`openai.bicep` creates the resource group `rg-macro-rescue` with one Azure OpenAI account and one
`gpt-5.4-mini` deployment.

- Pay per token (`DataZoneStandard`): no fixed cost. Data is processed inside the EU data zone.
- Access keys are disabled. Only identities with the role `Cognitive Services OpenAI User` can call
  the model.
- `capacity` is a limit in thousand tokens per minute, not a reservation.

`function.bicep` creates the function, see [the guide](../microsoft/README.md#deploy-the-function).
`logic-app.bicep` creates the flow with its own storage account, see [the guide](../microsoft/logic-app/README.md#deploy).

## Deploy

The login needs the right to create role assignments. Check the subscription first.

```shell
export SUBSCRIPTION="<your subscription>"
az account show --query name --output tsv
az deployment sub create \
  --subscription "$SUBSCRIPTION" \
  --name macro-rescue-openai \
  --location swedencentral \
  --template-file infra/openai.bicep \
  --parameters principalId="$(az ad signed-in-user show --query id --output tsv)"
```

Write the outputs `endpoint` and `deploymentName` to an untracked `.env` file:

```
AZURE_OPENAI_ENDPOINT=<endpoint>
AZURE_OPENAI_DEPLOYMENT=<deploymentName>
```

Run a command with these values: `uv run --all-extras --env-file .env <command>`.

## Remove

**This deletes the whole resource group: the Azure OpenAI account, and also the function and the flow with their storage and logs if you deployed them there.**

```shell
az group delete --subscription "$SUBSCRIPTION" --name rg-macro-rescue
```

A deleted account stays recoverable for 48 hours and blocks its name for that time.
