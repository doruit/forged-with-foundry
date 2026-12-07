#!/usr/bin/env bash
# Deploy SEC-002's control-owned Foundry project, Prompt Shields role, Application
# Insights and SOC alert, then register its prompt agent.
# Prerequisite: the shared root infra/ deployment and its infra/.env.
# Optional SOC email: SEC002_ALERT_EMAIL, or a hidden prompt when run in a
# terminal. Leave it empty to deploy the alert without a notification. It is
# passed as a secure Bicep parameter and never written to disk or printed.
set -euo pipefail

CONTROL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "${CONTROL_DIR}/../../.." && pwd)"
ENV_PATH="${REPO_ROOT}/infra/.env"
PYTHON="${PYTHON:-${REPO_ROOT}/.venv/bin/python}"

die() { echo "Error: $*" >&2; exit 1; }
[[ -f "${ENV_PATH}" ]] || die "Missing ${ENV_PATH}. Deploy the shared infra/ first."

env_value() { grep -E "^$1=" "${ENV_PATH}" | tail -1 | cut -d= -f2- | tr -d '"'"'"; }
SUBSCRIPTION_ID="$(env_value AZURE_SUBSCRIPTION_ID)"
RESOURCE_GROUP="$(env_value AZURE_RESOURCE_GROUP)"
ACCOUNT="$(env_value FOUNDRY_ACCOUNT_NAME)"
MODEL="$(env_value AZURE_OPENAI_CHAT_DEPLOYMENT)"
for name in SUBSCRIPTION_ID RESOURCE_GROUP ACCOUNT MODEL; do
  [[ -n "${!name}" ]] || die "Missing ${name} in ${ENV_PATH}"
done

CURRENT="$(az account show --query id -o tsv)"
[[ "${CURRENT}" == "${SUBSCRIPTION_ID}" ]] || die "Azure CLI subscription does not match infra/.env; run: az account set --subscription <id>"

az cognitiveservices account deployment show -g "${RESOURCE_GROUP}" -n "${ACCOUNT}" \
  --deployment-name "${MODEL}" --query name -o tsv >/dev/null \
  || die "Shared model deployment '${MODEL}' not found on ${ACCOUNT}"

ENABLE_ALERTING="${SEC002_ENABLE_ALERTING:-true}"
[[ "${ENABLE_ALERTING}" == "true" || "${ENABLE_ALERTING}" == "false" ]] || die "SEC002_ENABLE_ALERTING must be true or false"
ALERT_EMAIL="${SEC002_ALERT_EMAIL:-}"
if [[ "${ENABLE_ALERTING}" == "true" && -z "${SEC002_ALERT_EMAIL+set}" && -t 0 ]]; then
  read -r -s -p "SOC alert email (hidden; press Enter for none): " ALERT_EMAIL
  echo
fi
if [[ -n "${ALERT_EMAIL}" && "${ALERT_EMAIL}" != *@*.* ]]; then
  die "SEC002_ALERT_EMAIL is not an email address."
fi

PRINCIPAL_ID="$(az ad signed-in-user show --query id -o tsv)"

echo "Deploying SEC-002 resources into ${RESOURCE_GROUP} (account ${ACCOUNT})..."
OUTPUTS="$(az deployment group create \
  --resource-group "${RESOURCE_GROUP}" \
  --name sec-002 \
  --template-file "${CONTROL_DIR}/infra/main.bicep" \
  --parameters foundryAccountName="${ACCOUNT}" setupPrincipalId="${PRINCIPAL_ID}" \
               enableAlerting="${ENABLE_ALERTING}" alertEmail="${ALERT_EMAIL}" \
  --query properties.outputs -o json)"
unset ALERT_EMAIL

"${PYTHON}" "${CONTROL_DIR}/infra/agent_registry.py" register \
  --account "${ACCOUNT}" \
  --model "${MODEL}" \
  --outputs "${OUTPUTS}"

echo "SEC-002 deployed. Next: cd ${CONTROL_DIR} && ${PYTHON} -m src.sec_002 run --scenario poisoned-attachment"
