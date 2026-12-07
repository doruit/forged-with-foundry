"""Register or remove the SEC-002 prompt agent and record control-owned state."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

CONTROL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CONTROL_ROOT))

from azure.ai.projects import AIProjectClient  # noqa: E402
from azure.core.exceptions import HttpResponseError, ResourceNotFoundError  # noqa: E402
from azure.identity import AzureCliCredential  # noqa: E402

from src.sec_002 import AGENT_ID, CONTROL_ID  # noqa: E402
from src.sec_002.agent import agent_definition  # noqa: E402

STATE_PATH = CONTROL_ROOT / ".azure" / "deployment.json"
# Deleted in this order: dependants before the resources they point at.
_OWNED_OUTPUTS = (
    "alertRuleId",
    "actionGroupId",
    "metricsRoleAssignmentId",
    "promptShieldsRoleAssignmentId",
    "projectRoleAssignmentId",
    "appInsightsId",
    "workspaceId",
    "projectId",
)


def _client(endpoint: str) -> AIProjectClient:
    return AIProjectClient(endpoint=endpoint, credential=AzureCliCredential())


def register(arguments: argparse.Namespace) -> None:
    outputs = {key: value["value"] for key, value in json.loads(arguments.outputs).items()}
    project = _client(outputs["projectEndpoint"])
    # New role assignments can take a few minutes to propagate.
    for attempt in range(1, 13):
        try:
            version = project.agents.create_version(agent_name=AGENT_ID, definition=agent_definition(arguments.model))
            break
        except HttpResponseError as error:
            if error.status_code not in (401, 403) or attempt == 12:
                raise
            print(f"Waiting for role assignment to propagate (attempt {attempt}/12)...")
            time.sleep(15)
    state = {
        "control_id": CONTROL_ID,
        "foundryAccountName": arguments.account,
        "projectEndpoint": outputs["projectEndpoint"],
        "projectId": outputs["projectId"],
        "ownedResources": [outputs[key] for key in _OWNED_OUTPUTS if outputs[key]],
        "alertingEnabled": bool(outputs["alertRuleId"]),
        "appInsightsConnectionString": outputs["appInsightsConnectionString"] or None,
        "alertRuleId": outputs["alertRuleId"] or None,
        "modelDeployment": arguments.model,
        "agentName": AGENT_ID,
        "agentVersion": str(version.version),
    }
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"Registered {AGENT_ID} version {version.version}; state written to {STATE_PATH}")


def delete_agent(state: dict) -> None:
    """Delete the agent and verify it is gone; raise on any other failure."""
    if state.get("control_id") != CONTROL_ID or state.get("agentName") != AGENT_ID:
        raise SystemExit(f"State file is not {CONTROL_ID} state; refusing to delete anything.")
    project = _client(state["projectEndpoint"])
    try:
        project.agents.delete(AGENT_ID)
        print(f"Deleted agent {AGENT_ID}")
    except ResourceNotFoundError:
        print(f"Agent {AGENT_ID} already absent")
    try:
        project.agents.get(AGENT_ID)
    except ResourceNotFoundError:
        print(f"Verified: agent {AGENT_ID} absent")
    else:
        raise SystemExit(f"Agent {AGENT_ID} still present after delete")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("register")
    add.add_argument("--account", required=True)
    add.add_argument("--model", required=True)
    add.add_argument("--outputs", required=True)
    register(parser.parse_args())


if __name__ == "__main__":
    main()
