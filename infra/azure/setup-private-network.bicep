// Stage 1 only: private network and an empty runtime host.
// This template does not deploy an app, change the PostgreSQL server's public
// access setting, attach the production share, or move production traffic.
targetScope = 'resourceGroup'

@description('Location of both the new VNet and Container Apps environment; can differ from the PostgreSQL region.')
param location string

@allowed(['container-apps', 'app-service', 'flex'])
@description('Select the runtime; flex creates only the network for an existing FC1 plan.')
param hosting string = 'container-apps'

@minLength(3)
@maxLength(20)
@description('Unused lowercase resource name prefix for this environment.')
param namePrefix string

@description('Non-overlapping private address space, reviewed before deployment.')
param vnetCidr string

@description('Subnet inside the VNet dedicated to the selected runtime; use /26 or larger.')
param appsCidr string

@description('Separate subnet inside the VNet for the PostgreSQL private endpoint.')
param endpointCidr string

@description('Full Azure resource ID of the existing PostgreSQL Flexible Server; backend network and DB remain separate resources.')
param postgresResourceId string

resource network 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: '${namePrefix}-vnet'
  location: location
  properties: {
    addressSpace: {
      addressPrefixes: [vnetCidr]
    }
  }
}

resource appsSubnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' = {
  parent: network
  name: 'apps'
  properties: {
    addressPrefix: appsCidr
    delegations: [
      {
        name: 'runtime'
        properties: {
          serviceName: hosting == 'app-service' ? 'Microsoft.Web/serverFarms' : 'Microsoft.App/environments'
        }
      }
    ]
  }
}

resource endpointSubnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' = {
  parent: network
  name: 'data-endpoints'
  dependsOn: [appsSubnet]
  properties: {
    addressPrefix: endpointCidr
    privateEndpointNetworkPolicies: 'Disabled'
  }
}

resource env 'Microsoft.App/managedEnvironments@2024-03-01' = if (hosting == 'container-apps') {
  name: '${namePrefix}-env'
  location: location
  properties: {
    // The app ingress is a later decision; the database connection is private.
    vnetConfiguration: {
      infrastructureSubnetId: appsSubnet.id
      internal: false
    }
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ]
    appLogsConfiguration: {
      destination: 'azure-monitor'
    }
  }
}

// The plan is separate from the current production app. A future Linux Web
// App must opt in to VNet integration using the output subnet ID.
resource plan 'Microsoft.Web/serverfarms@2023-12-01' = if (hosting == 'app-service') {
  name: '${namePrefix}-plan'
  location: location
  kind: 'linux'
  sku: {
    name: 'B1'
    tier: 'Basic'
    capacity: 1
  }
  properties: {
    reserved: true
  }
}

resource dns 'Microsoft.Network/privateDnsZones@2020-06-01' = {
  name: 'privatelink.postgres.database.azure.com'
  location: 'global'
}

resource link 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2020-06-01' = {
  parent: dns
  name: '${namePrefix}-dns-link'
  location: 'global'
  properties: {
    registrationEnabled: false
    virtualNetwork: {
      id: network.id
    }
  }
}

resource endpoint 'Microsoft.Network/privateEndpoints@2024-05-01' = {
  name: '${namePrefix}-postgres-pe'
  location: location
  properties: {
    subnet: {
      id: endpointSubnet.id
    }
    privateLinkServiceConnections: [
      {
        name: 'postgres'
        properties: {
          privateLinkServiceId: postgresResourceId
          groupIds: ['postgresqlServer']
        }
      }
    ]
  }
}

resource dnsGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2024-05-01' = {
  parent: endpoint
  name: 'postgres'
  properties: {
    privateDnsZoneConfigs: [
      {
        name: 'postgres'
        properties: {
          privateDnsZoneId: dns.id
        }
      }
    ]
  }
}

output runtimeHostId string = hosting == 'flex' ? '' : (hosting == 'container-apps' ? env!.id : plan!.id)
output runtimeSubnetId string = appsSubnet.id
output endpointId string = endpoint.id
output privateDnsZoneName string = dns.name
