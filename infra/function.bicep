@description('Region. It must offer the Flex Consumption plan.')
param location string = resourceGroup().location

@description('Name of the Azure OpenAI account in this resource group. Empty: the function runs without a model and unclear brand texts go to the review list.')
param openAiAccountName string = ''

@description('Name of the model deployment.')
param openAiDeploymentName string = 'gpt-5.4-mini'

@description('Highest number of on-demand instances per function group.')
@minValue(1)
@maxValue(10)
param maximumInstanceCount int = 2

@description('Requests one instance handles at the same time. The default for Python is 1, which sends the next call to a cold instance.')
@minValue(1)
@maxValue(16)
param requestsPerInstance int = 4

@allowed([512, 2048, 4096])
param instanceMemoryMB int = 2048

@description('Ingestion limit of the log workspace in GB per day.')
param logDailyQuotaGb string = '0.1'

var suffix = uniqueString(resourceGroup().id)
var functionName = 'func-macro-rescue-${suffix}'
var packageContainer = 'app-package'
var useModel = !empty(openAiAccountName)
var roles = {
  storageBlobDataOwner: 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'
  monitoringMetricsPublisher: '3913510d-42f4-4e42-8a64-420c390055eb'
  openAiUser: '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
}

resource openAi 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = if (useModel) {
  name: useModel ? openAiAccountName : 'none'
}

resource storage 'Microsoft.Storage/storageAccounts@2024-01-01' = {
  name: take('stmacro${suffix}', 24)
  location: location
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    defaultToOAuthAuthentication: true
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }

  resource blobs 'blobServices' = {
    name: 'default'

    resource package 'containers' = {
      name: packageContainer
      properties: {
        publicAccess: 'None'
      }
    }
  }
}

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-macro-rescue-${suffix}'
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
    workspaceCapping: {
      dailyQuotaGb: json(logDailyQuotaGb)
    }
  }
}

resource insights 'Microsoft.Insights/components@2020-02-02' = {
  name: 'appi-macro-rescue-${suffix}'
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: workspace.id
    DisableLocalAuth: true
  }
}

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: 'plan-macro-rescue-${suffix}'
  location: location
  kind: 'functionapp'
  sku: {
    name: 'FC1'
    tier: 'FlexConsumption'
  }
  properties: {
    reserved: true
  }
}

resource app 'Microsoft.Web/sites@2024-04-01' = {
  name: functionName
  location: location
  kind: 'functionapp,linux'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    siteConfig: {
      minTlsVersion: '1.2'
      ftpsState: 'Disabled'
    }
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storage.properties.primaryEndpoints.blob}${packageContainer}'
          authentication: {
            type: 'SystemAssignedIdentity'
          }
        }
      }
      scaleAndConcurrency: {
        alwaysReady: []
        maximumInstanceCount: maximumInstanceCount
        instanceMemoryMB: instanceMemoryMB
        triggers: {
          http: {
            perInstanceConcurrency: requestsPerInstance
          }
        }
      }
      runtime: {
        name: 'python'
        version: '3.13'
      }
    }
  }
  dependsOn: [
    storage::blobs::package
  ]

  resource basicFtp 'basicPublishingCredentialsPolicies' = {
    name: 'ftp'
    properties: {
      allow: false
    }
  }

  resource basicScm 'basicPublishingCredentialsPolicies' = {
    name: 'scm'
    properties: {
      allow: false
    }
  }
}

resource storageRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, app.id, roles.storageBlobDataOwner)
  scope: storage
  properties: {
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataOwner)
  }
}

resource insightsRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(insights.id, app.id, roles.monitoringMetricsPublisher)
  scope: insights
  properties: {
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.monitoringMetricsPublisher)
  }
}

resource openAiRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (useModel) {
  name: guid(resourceGroup().id, openAiAccountName, app.id, roles.openAiUser)
  scope: openAi
  properties: {
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.openAiUser)
  }
}

resource settings 'Microsoft.Web/sites/config@2024-04-01' = {
  parent: app
  name: 'appsettings'
  properties: union(
    {
      AzureWebJobsStorage__accountName: storage.name
      AzureWebJobsStorage__credential: 'managedidentity'
      APPLICATIONINSIGHTS_CONNECTION_STRING: insights.properties.ConnectionString
      APPLICATIONINSIGHTS_AUTHENTICATION_STRING: 'Authorization=AAD'
    },
    useModel
      ? {
          AZURE_OPENAI_ENDPOINT: openAi!.properties.endpoint
          AZURE_OPENAI_DEPLOYMENT: openAiDeploymentName
        }
      : {}
  )
  dependsOn: [
    storageRole
  ]
}

output functionName string = app.name
output functionUrl string = 'https://${app.properties.defaultHostName}'
