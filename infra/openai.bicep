targetScope = 'subscription'

@description('Region of the resource group and the Azure OpenAI account.')
param location string = 'swedencentral'

@description('Name of the resource group.')
param resourceGroupName string = 'rg-macro-rescue'

@description('Object id of the user or managed identity that calls the model.')
param principalId string

@allowed(['User', 'ServicePrincipal', 'Group'])
param principalType string = 'User'

@description('Throughput limit in thousand tokens per minute. It is a limit, not a reservation.')
param capacity int = 50

resource group 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: resourceGroupName
  location: location
}

module account 'openai-account.bicep' = {
  name: 'openai-account'
  scope: group
  params: {
    location: location
    principalId: principalId
    principalType: principalType
    capacity: capacity
  }
}

output endpoint string = account.outputs.endpoint
output deploymentName string = account.outputs.deploymentName
