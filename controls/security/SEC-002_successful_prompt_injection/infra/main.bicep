targetScope = 'resourceGroup'

@description('Existing shared Foundry account created by the root infra/ deployment. Also serves Content Safety Prompt Shields.')
param foundryAccountName string

@description('Object ID of the person running the demo.')
param setupPrincipalId string

@description('Deploy the SOC notification path (Application Insights, log alert, optional action group). Set false where subscription policy disallows these resource types; the inline ACS stop works either way.')
param enableAlerting bool = true

@secure()
@description('Optional SOC email for the action group. Secure so it stays out of deployment history. Empty: the alert still fires and is visible in Azure Monitor, without a notification.')
param alertEmail string = ''

param location string = resourceGroup().location
param projectName string = 'sec-002'
param suffix string = uniqueString(resourceGroup().id, 'sec-002')

var tags = {
  'control-id': 'SEC-002'
  purpose: 'synthetic-prompt-injection-demo'
}
// Role assignments carry no tags; this description marks them as SEC-002-owned for cleanup.
var ownedDescription = 'control-id=SEC-002'
var foundryUserRoleId = '53ca6127-db72-4b80-b1b0-d745d6d5456d'
var cognitiveServicesUserRoleId = 'a97b65f3-24c7-4388-baec-2e87135dc908'
var monitoringMetricsPublisherRoleId = '3913510d-42f4-4e42-8a64-420c390055eb'

resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: foundryAccountName
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  parent: account
  name: projectName
  location: location
  tags: tags
  identity: { type: 'SystemAssigned' }
  properties: {
    displayName: 'SEC-002 successful prompt injection demo'
    description: 'Control-owned project for the synthetic SEC-002 refund desk agent.'
  }
}

resource projectFoundryUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: project
  name: guid(project.id, setupPrincipalId, 'sec-002-foundry-user')
  properties: {
    principalId: setupPrincipalId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', foundryUserRoleId)
    description: ownedDescription
  }
}

// Prompt Shields is a data-plane call on the account endpoint, so this role is
// scoped to the shared account. Cleanup removes only this assignment.
resource promptShieldsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: account
  name: guid(account.id, setupPrincipalId, 'sec-002-prompt-shields')
  properties: {
    principalId: setupPrincipalId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cognitiveServicesUserRoleId)
    description: ownedDescription
  }
}

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = if (enableAlerting) {
  name: 'sec002-logs-${suffix}'
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
    workspaceCapping: { dailyQuotaGb: 1 }
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = if (enableAlerting) {
  name: 'sec002-appi-${suffix}'
  location: location
  kind: 'other'
  tags: tags
  properties: {
    Application_Type: 'other'
    WorkspaceResourceId: workspace.id
    DisableLocalAuth: true
  }
}

resource metricsPublisher 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (enableAlerting) {
  scope: appInsights
  name: guid(appInsights.id, setupPrincipalId, 'sec-002-metrics-publisher')
  properties: {
    principalId: setupPrincipalId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', monitoringMetricsPublisherRoleId)
    description: ownedDescription
  }
}

var notify = enableAlerting && !empty(alertEmail)

resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = if (notify) {
  name: 'sec002-soc-${suffix}'
  location: 'global'
  tags: tags
  properties: {
    groupShortName: 'sec002soc'
    enabled: true
    emailReceivers: [
      {
        name: 'soc'
        emailAddress: alertEmail
        useCommonAlertSchema: true
      }
    ]
  }
}

resource incidentAlert 'Microsoft.Insights/scheduledQueryRules@2023-12-01' = if (enableAlerting) {
  name: 'sec002-confirmed-injection-${suffix}'
  location: location
  tags: tags
  properties: {
    displayName: 'SEC-002 confirmed prompt injection blocked at the action boundary'
    description: 'Fires on one ACS deny with reason sec_002_confirmed_injection: an action argument came from untrusted content. SOC incident; the refund was already stopped inline by ACS.'
    severity: 1
    enabled: true
    scopes: [appInsights.id]
    evaluationFrequency: 'PT5M'
    windowSize: 'PT5M'
    autoMitigate: false
    criteria: {
      allOf: [
        {
          query: 'customMetrics | where name == "acs_intervention_deny_total" | where tostring(customDimensions.policy_id) == "sec_002_argument_provenance" | where tostring(customDimensions.reason_code) == "sec_002_confirmed_injection"'
          timeAggregation: 'Count'
          operator: 'GreaterThan'
          threshold: 0
          failingPeriods: {
            numberOfEvaluationPeriods: 1
            minFailingPeriodsToAlert: 1
          }
        }
      ]
    }
    actions: {
      actionGroups: notify ? [actionGroup.id] : []
    }
  }
}

output projectId string = project.id
output projectEndpoint string = 'https://${foundryAccountName}.services.ai.azure.com/api/projects/${projectName}'
output projectRoleAssignmentId string = projectFoundryUser.id
output promptShieldsRoleAssignmentId string = promptShieldsUser.id
output metricsRoleAssignmentId string = enableAlerting ? metricsPublisher.id : ''
output workspaceId string = enableAlerting ? workspace.id : ''
output appInsightsId string = enableAlerting ? appInsights.id : ''
output appInsightsConnectionString string = enableAlerting ? appInsights!.properties.ConnectionString : ''
output actionGroupId string = notify ? actionGroup.id : ''
output alertRuleId string = enableAlerting ? incidentAlert.id : ''
