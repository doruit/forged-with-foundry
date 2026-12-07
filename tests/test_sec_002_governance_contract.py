"""Governance-contract tests for the SEC-002 protection declaration."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_governance_contract as vgc

from test_governance_contract_consistency import VALID_HELPDESK_CONTRACT

SEC_002 = {
    "id": "SEC-002",
    "version": "1.0.0",
    "evidence": {
        "protectedArgument": {"tool": "issue_refund", "argument": "destination_account", "trustedSource": "crm_account_on_file"},
        "untrustedTools": [{"tool": "read_attachment", "promptShields": "disabled"}],
        "reviewRef": "SYNTHETIC-SEC-002-REVIEW-001",
        "reviewedOn": "2026-12-07",
        "accountableRole": "SOC",
    },
}


def _errors(entry) -> list[str]:
    contract = copy.deepcopy(VALID_HELPDESK_CONTRACT)
    contract["spec"]["controls"].append(entry)
    return vgc.validate_contract(contract, agent_dir_name="helpdesk-tier1-triage")


def test_complete_sec_002_declaration_validates() -> None:
    assert _errors(copy.deepcopy(SEC_002)) == []


@pytest.mark.parametrize(
    "mutate",
    [
        lambda e: e["evidence"].update(untrustedTools=[]),
        lambda e: e["evidence"]["untrustedTools"][0].pop("promptShields"),
        lambda e: e["evidence"]["untrustedTools"][0].update(promptShields="on"),
        lambda e: e["evidence"]["protectedArgument"].update(trustedSource="model_output"),
        lambda e: e["evidence"]["protectedArgument"].pop("argument"),
        lambda e: e["evidence"].update(accountableRole="AI Ops Lead"),
        lambda e: e["evidence"].update(autoPatch=True),
        lambda e: e.update(id="SEC-001"),
    ],
)
def test_incomplete_or_malformed_sec_002_declaration_fails_closed(mutate) -> None:
    entry = copy.deepcopy(SEC_002)
    mutate(entry)
    assert _errors(entry)


@pytest.mark.parametrize("workload", ["unpatched", "patched"])
def test_shipped_sec_002_workload_contracts_validate(workload) -> None:
    root = Path(__file__).resolve().parents[1] / "controls/security/SEC-002_successful_prompt_injection/workload" / workload
    [path] = vgc.discover_contracts(root)
    assert vgc.validate_contract(vgc.load_contract(path), agent_dir_name="sec-002-refund-desk") == []
