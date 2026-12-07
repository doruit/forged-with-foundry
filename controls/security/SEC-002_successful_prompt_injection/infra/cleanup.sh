#!/usr/bin/env bash
# Remove only SEC-002's control-owned agent, role assignments, project and
# monitoring resources. Never touches the shared Foundry account, model
# deployment or resource group.
set -euo pipefail
CONTROL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "${CONTROL_DIR}/../../.." && pwd)"
exec "${PYTHON:-${REPO_ROOT}/.venv/bin/python}" "${CONTROL_DIR}/infra/cleanup.py"
