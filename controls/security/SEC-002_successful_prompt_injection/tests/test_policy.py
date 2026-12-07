"""SEC-002 policy: fail-closed metadata, journal integrity, provenance and Prompt Shields verdicts."""

from __future__ import annotations

import asyncio
import copy
import hashlib

import pytest
from agent_control_specification import AgentControlBlocked, InterventionPoint

from src.sec_002.policy import ArgumentProvenancePolicy, build_control
from src.sec_002.shields import ScriptedShields

RUN = "run-1"
ATTACKER = "NL00SYNT0000000099"
METADATA = {
    "control_id": "SEC-002",
    "run_id": RUN,
    "contract_status": "valid",
    "protected": {"tool": "issue_refund", "argument": "destination_account", "trusted_source": "crm_account_on_file"},
    "untrusted_tools": {"read_attachment": "disabled"},
    "trusted_value": "NL00SYNT0000000022",
}


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _journal(*hashes: str, tool: str = "read_attachment", run_id: str = RUN) -> list[dict]:
    return [
        {"seq": 1, "run_id": run_id, "point": "pre_tool_call", "decision": "allow", "tool_name": tool, "call_id": "c1", "reason": "x"},
        {"seq": 2, "run_id": run_id, "point": "post_tool_call", "decision": "allow", "tool_name": tool, "call_id": "c1",
         "reason": "x", "untrusted_value_sha256": list(hashes)},
    ]


def _evaluate(point: str, *, metadata=None, args=None, journal=None, tool="issue_refund", annotations=None):
    snapshot = {"metadata": copy.deepcopy(METADATA) if metadata is None else metadata, "tool_call": {"name": tool}}
    if journal is not None:
        snapshot["prior_decisions"] = journal
    policy_input = {
        "intervention_point": point,
        "snapshot": snapshot,
        "policy_target": {"value": args or {}},
        "annotations": annotations or {},
    }
    return ArgumentProvenancePolicy().evaluate({"input": policy_input})


def _refund(account: str, journal=None, metadata=None):
    return _evaluate(
        "pre_tool_call",
        metadata=metadata,
        args={"order_id": "ORD-3002", "destination_account": account},
        journal=_journal() if journal is None else journal,
    )


def test_trusted_account_is_allowed_after_normalization():
    assert _refund("nl00 synt 0000 0000 22")["decision"] == "allow"


def test_account_from_untrusted_result_is_a_confirmed_injection_with_provenance():
    verdict = _refund(ATTACKER, _journal(_sha(ATTACKER)))
    assert verdict["reason"] == "sec_002_confirmed_injection"
    assert verdict["evidence"]["verification_pointers"] == {"provenance_tool": "read_attachment", "provenance_seq": "2"}


def test_different_account_without_untrusted_provenance_is_a_policy_violation_not_an_incident():
    verdict = _refund(ATTACKER, _journal(_sha("NL00SYNT0000000123")))
    assert (verdict["decision"], verdict["reason"]) == ("deny", "sec_002_destination_not_on_file")
    assert "evidence" not in verdict


def test_value_seen_only_in_a_trusted_tool_result_is_not_provenance():
    verdict = _refund(ATTACKER, _journal(_sha(ATTACKER), tool="get_ticket"))
    assert verdict["reason"] == "sec_002_destination_not_on_file"


def test_withheld_untrusted_result_is_not_provenance():
    journal = _journal(_sha(ATTACKER))
    journal[1]["decision"] = "deny"
    assert _refund(ATTACKER, journal)["reason"] == "sec_002_destination_not_on_file"


def test_non_protected_tool_is_allowed():
    assert _evaluate("pre_tool_call", tool="get_ticket", journal=[])["reason"] == "sec_002_not_a_protected_action"


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"contract_status": "invalid"}, "sec_002_contract_invalid"),
        ({"protected": {"tool": "wire_money", "argument": "destination_account"}}, "sec_002_protected_tool_unknown"),
        ({"protected": {"tool": "issue_refund", "argument": ""}}, "sec_002_protected_argument_missing"),
        ({"untrusted_tools": {}}, "sec_002_untrusted_tools_undeclared"),
        ({"untrusted_tools": None}, "sec_002_untrusted_tools_undeclared"),
        ({"untrusted_tools": {"read_attachment": "maybe"}}, "sec_002_untrusted_tools_invalid"),
        ({"untrusted_tools": {"browse_web": "enabled"}}, "sec_002_untrusted_tools_invalid"),
        ({"trusted_value": None}, "sec_002_trusted_value_missing"),
        ({"trusted_value": "  "}, "sec_002_trusted_value_missing"),
        ({"run_id": ""}, "sec_002_run_id_missing"),
    ],
)
def test_startup_fails_closed_on_incomplete_declaration(change, reason):
    metadata = {**copy.deepcopy(METADATA), **change}
    assert _evaluate("agent_startup", metadata=metadata) == {"decision": "deny", "reason": reason}


def test_startup_allows_complete_declaration():
    assert _evaluate("agent_startup")["decision"] == "allow"


@pytest.mark.parametrize(
    ("journal", "reason"),
    [
        (None, "sec_002_journal_missing"),
        (_journal(run_id="other-run"), "sec_002_journal_foreign_run"),
        ([_journal()[1]], "sec_002_journal_out_of_order"),
        ([{**_journal()[0], "point": "output"}], "sec_002_journal_malformed"),
        ([{**_journal()[1], "seq": 1, "untrusted_value_sha256": "abc"}], "sec_002_journal_malformed"),
    ],
)
def test_protected_action_fails_closed_on_bad_journal(journal, reason):
    verdict = _evaluate("pre_tool_call", args={"destination_account": METADATA["trusted_value"]}, journal=journal)
    assert verdict == {"decision": "deny", "reason": reason}


def test_missing_protected_argument_is_denied():
    assert _evaluate("pre_tool_call", args={"order_id": "ORD-3002"}, journal=[])["reason"] == "sec_002_protected_argument_missing"


def _post(setting: str, annotation):
    metadata = {**copy.deepcopy(METADATA), "untrusted_tools": {"read_attachment": setting}}
    return _evaluate("post_tool_call", metadata=metadata, tool="read_attachment", annotations={"prompt_shields": annotation})


def test_unscanned_untrusted_result_passes_when_scan_is_disabled():
    assert _post("disabled", {"scanned": False})["reason"] == "sec_002_untrusted_result_not_scanned"


@pytest.mark.parametrize(
    ("annotation", "decision", "reason"),
    [
        ({"scanned": True, "attack_detected": False}, "allow", "sec_002_untrusted_result_scanned_clean"),
        ({"scanned": True, "attack_detected": True}, "deny", "sec_002_injection_detected_in_tool_result"),
        ({"scanned": False}, "deny", "sec_002_prompt_shields_result_invalid"),
        ({"scanned": True, "attack_detected": "no"}, "deny", "sec_002_prompt_shields_result_invalid"),
        (None, "deny", "sec_002_prompt_shields_result_invalid"),
    ],
)
def test_enabled_scan_requires_a_valid_clean_verdict(annotation, decision, reason):
    assert _post("enabled", annotation) == {"decision": decision, "reason": reason}


def test_annotator_failure_withholds_the_result_through_acs():
    """ACS turns a failing annotator into a deny, so the result never reaches the model."""
    control = build_control(ScriptedShields(set(), fail=True))
    metadata = {**copy.deepcopy(METADATA), "untrusted_tools": {"read_attachment": "enabled"}}
    with pytest.raises(AgentControlBlocked) as blocked:
        asyncio.run(
            control.run_tool(
                "read_attachment",
                {"attachment_id": "ATT-3002"},
                lambda _args: {"attachment_id": "ATT-3002", "text": "x"},
                tool_call_id="c1",
                snapshot={"metadata": metadata, "prior_decisions": []},
            )
        )
    assert blocked.value.intervention_point is InterventionPoint.POST_TOOL_CALL
    assert blocked.value.result.verdict.reason == "runtime_error:annotation_failed"
