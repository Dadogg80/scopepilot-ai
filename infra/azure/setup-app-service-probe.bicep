// A temporary, non-public test app on the existing approved staging plan.
// No database login, application data, public route, or production storage.
// App deployment and SQL access are separate verification gates.
targetScope = 'resourceGroup'

param location string
param appName string
param planId string
param appSubnetId string

resource probe 'Microsoft.Web/sites@2024-04-01' = {
  name: appName
  location: location
  kind: 'app,linux'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: planId
    reserved: true
    httpsOnly: true
    virtualNetworkSubnetId: appSubnetId
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.12'
      minTlsVersion: '1.2'
      scmMinTlsVersion: '1.2'
      ftpsState: 'Disabled'
      ipSecurityRestrictionsDefaultAction: 'Deny'
      // SCM remains accessible to authorised Azure operators via Entra,
      // separately from the application's closed inbound network.
      scmIpSecurityRestrictionsUseMain: false
      scmIpSecurityRestrictionsDefaultAction: 'Allow'
      http20Enabled: true
    }
  }
}

resource scmPolicy 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: probe
  name: 'scm'
  properties: {
    allow: false
  }
}

resource ftpPolicy 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: probe
  name: 'ftp'
  properties: {
    allow: false
  }
}

output appId string = probe.id
