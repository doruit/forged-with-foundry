"""Cleanup must check ownership (including the role on the shared account), treat only 'not found' as absent, and verify."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

# Load under a control-specific name: several controls ship an infra/cleanup.py.
_SPEC = importlib.util.spec_from_file_location(
    "sec_002_cleanup", Path(__file__).resolve().parents[1] / "infra" / "cleanup.py"
)
cleanup = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(cleanup)

SUB = "/subscriptions/00000000-0000-0000-0000-000000000000"
RG = f"{SUB}/resourceGroups/rg/providers"
ACCOUNT = f"{RG}/Microsoft.CognitiveServices/accounts/acc"
PROJECT = f"{ACCOUNT}/projects/sec-002"
APPI = f"{RG}/Microsoft.Insights/components/sec002-appi"
WORKSPACE = f"{RG}/Microsoft.OperationalInsights/workspaces/sec002-logs"
RULE = f"{RG}/Microsoft.Insights/scheduledQueryRules/sec002-confirmed-injection"
SHIELDS_ROLE = f"{ACCOUNT}/providers/Microsoft.Authorization/roleAssignments/r1"
PROJECT_ROLE = f"{PROJECT}/providers/Microsoft.Authorization/roleAssignments/r2"
OWNED = [RULE, SHIELDS_ROLE, PROJECT_ROLE, APPI, WORKSPACE, PROJECT]
STATE = {"control_id": "SEC-002", "projectId": PROJECT, "ownedResources": OWNED}


def _result(code=0, stdout="", stderr=""):
    return subprocess.CompletedProcess([], code, stdout, stderr)


class FakeAzure:
    def __init__(self, *, role_description="control-id=SEC-002", read_error=None):
        self.present = set(OWNED)
        self.role_description = role_description
        self.read_error = read_error
        self.deleted: list[str] = []

    def _resource(self, url: str) -> str:
        return next(resource for resource in sorted(OWNED, key=len, reverse=True) if f"{resource}?" in url)

    def __call__(self, *arguments):
        if arguments[:2] == ("account", "show"):
            return _result(stdout=json.dumps({"id": SUB.rsplit("/", 1)[-1]}))
        method, url = arguments[2], arguments[-1]
        resource = self._resource(url)
        if method == "get":
            if self.read_error:
                return _result(1, stderr=self.read_error)
            if resource not in self.present:
                return _result(1, stderr="(ResourceNotFound)")
            if "roleAssignments" in resource:
                return _result(stdout=json.dumps({"properties": {"description": self.role_description}}))
            return _result(stdout=json.dumps({"tags": {"control-id": "SEC-002"}}))
        self.present.discard(resource)
        self.deleted.append(resource)
        return _result()


def test_cleanup_deletes_every_owned_resource_and_verifies(monkeypatch):
    fake = FakeAzure()
    monkeypatch.setattr(cleanup, "az", fake)
    agent = []
    cleanup.cleanup(STATE, delete_agent=lambda: agent.append(True), sleep=lambda _s: None)
    assert agent == [True]
    assert fake.deleted == OWNED and fake.present == set()


def test_role_on_shared_account_without_sec_002_marker_is_never_deleted(monkeypatch):
    fake = FakeAzure(role_description="granted by the platform team")
    monkeypatch.setattr(cleanup, "az", fake)
    with pytest.raises(cleanup.CleanupError, match="not owned"):
        cleanup.cleanup(STATE, delete_agent=lambda: pytest.fail("nothing may be deleted"), sleep=lambda _s: None)
    assert fake.deleted == []


def test_cli_failure_is_not_treated_as_absent(monkeypatch):
    monkeypatch.setattr(cleanup, "az", FakeAzure(read_error="AADSTS700082: refresh token expired"))
    with pytest.raises(cleanup.CleanupError):
        cleanup.cleanup(STATE, delete_agent=lambda: None, sleep=lambda _s: None)


def test_plain_http_404_after_workspace_force_delete_counts_as_absent(monkeypatch):
    class Bare404(FakeAzure):
        def __call__(self, *arguments):
            result = super().__call__(*arguments)
            if arguments[:2] != ("account", "show") and arguments[2] == "get" and "(ResourceNotFound)" in result.stderr:
                return _result(1, stderr="ERROR: Not Found")
            return result

    fake = Bare404()
    monkeypatch.setattr(cleanup, "az", fake)
    cleanup.cleanup(STATE, delete_agent=lambda: None, sleep=lambda _s: None)
    assert fake.present == set()


def test_foreign_state_file_is_refused():
    with pytest.raises(cleanup.CleanupError, match="not SEC-002 state"):
        cleanup.cleanup({**STATE, "control_id": "RUN-006"}, delete_agent=lambda: None)
