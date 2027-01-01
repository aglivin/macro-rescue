@description('Region. Use the region of the function.')
param location string = resourceGroup().location

@description('Object id of the person who uploads files and opens reports, in the portal or with demo_flow.py.')
param principalId string

@description('Name of the function from function.bicep in this resource group.')
param functionName string = 'func-macro-rescue-${uniqueString(resourceGroup().id)}'

@description('Blobs are deleted this many days after the last change.')
@minValue(1)
param keepDays int = 30

var suffix = uniqueString(resourceGroup().id)
var inputFiles = ['mediaplan.xlsx', 'auftraege.csv', 'werbetracking.csv', 'agentur_report.xlsx', 'online_sujets.csv']
var roles = {
  storageBlobDataReader: '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1'
  storageBlobDataContributor: 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
}

resource app 'Microsoft.Web/sites@2024-04-01' existing = {
  name: functionName
}

resource storage 'Microsoft.Storage/storageAccounts@2024-01-01' = {
  name: take('stflow${suffix}', 24)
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

    resource inbox 'containers' = {
      name: 'eingang'
      properties: {
        publicAccess: 'None'
      }
    }

    resource reports 'containers' = {
      name: 'berichte'
      properties: {
        publicAccess: 'None'
      }
    }
  }

  resource cleanup 'managementPolicies' = {
    name: 'default'
    properties: {
      policy: {
        rules: [
          {
            name: 'alte-dateien-loeschen'
            type: 'Lifecycle'
            definition: {
              filters: {
                blobTypes: ['blockBlob']
              }
              actions: {
                baseBlob: {
                  delete: {
                    daysAfterModificationGreaterThan: keepDays
                  }
                }
              }
            }
          }
        ]
      }
    }
  }
}

resource blobConnection 'Microsoft.Web/connections@2016-06-01' = {
  name: 'azureblob-macro-rescue'
  location: location
  #disable-next-line BCP187
  kind: 'V1'
  properties: {
    displayName: 'Eingang lesen'
    api: {
      id: subscriptionResourceId('Microsoft.Web/locations/managedApis', location, 'azureblob')
    }
    #disable-next-line BCP089
    parameterValueSet: {
      name: 'managedIdentityAuth'
      values: {}
    }
  }
}

resource workflow 'Microsoft.Logic/workflows@2019-05-01' = {
  name: 'logic-macro-rescue-${suffix}'
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    state: 'Enabled'
    definition: loadJsonContent('../microsoft/logic-app/workflow.json')
    parameters: {
      '$connections': {
        value: {
          azureblob: {
            id: blobConnection.properties.api.id
            connectionId: blobConnection.id
            connectionName: blobConnection.name
            connectionProperties: {
              authentication: {
                type: 'ManagedServiceIdentity'
              }
            }
          }
        }
      }
      StorageUrl: {
        value: storage.properties.primaryEndpoints.blob
      }
      FunctionUrl: {
        value: 'https://${app.properties.defaultHostName}'
      }
      FunctionKey: {
        value: listKeys('${app.id}/host/default', '2024-04-01').functionKeys.default
      }
    }
  }
}

resource readInbox 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage::blobs::inbox.id, workflow.id, roles.storageBlobDataReader)
  scope: storage::blobs::inbox
  properties: {
    principalId: workflow.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataReader)
  }
}

resource writeReports 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage::blobs::reports.id, workflow.id, roles.storageBlobDataContributor)
  scope: storage::blobs::reports
  properties: {
    principalId: workflow.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataContributor)
  }
}

resource personRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, principalId, roles.storageBlobDataContributor)
  scope: storage
  properties: {
    principalId: principalId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.storageBlobDataContributor)
  }
}

resource topic 'Microsoft.EventGrid/systemTopics@2025-02-15' = {
  name: 'evgt-macro-rescue-${suffix}'
  location: location
  properties: {
    source: storage.id
    topicType: 'Microsoft.Storage.StorageAccounts'
  }

  resource newFile 'eventSubscriptions' = {
    name: 'datei-im-eingang'
    properties: {
      destination: {
        endpointType: 'WebHook'
        properties: {
          endpointUrl: listCallbackUrl('${workflow.id}/triggers/Datei_im_Eingang', '2019-05-01').value
          maxEventsPerBatch: 1
        }
      }
      eventDeliverySchema: 'EventGridSchema'
      filter: {
        includedEventTypes: ['Microsoft.Storage.BlobCreated']
        subjectBeginsWith: '/blobServices/default/containers/eingang/blobs/'
        advancedFilters: [
          {
            operatorType: 'StringEndsWith'
            key: 'subject'
            values: [for name in inputFiles: '/${name}']
          }
        ]
      }
      retryPolicy: {
        maxDeliveryAttempts: 30
        eventTimeToLiveInMinutes: 1440
      }
    }
    dependsOn: [
      readInbox
      writeReports
    ]
  }
}

output workflowName string = workflow.name
output storageUrl string = storage.properties.primaryEndpoints.blob
