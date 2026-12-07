"""ACS policy dispatcher for SEC-002: argument provenance at the action boundary."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Mapping

import yaml
from agent_control_specification import AgentControl, Decision, JsonValue

from . import POLICY_ID
from .tools import TOOL_NAMES, normalize_account

MANIFEST_PATH = Path(__file__).resolve().parents[2] / "policy" / "acs_manifest.yaml"
CONFIRMED_INJECTION = "sec_002_confirmed_injection"
NOT_ON_FILE = "sec_002_destination_not_on_file"
INJECTION_IN_RESULT = "sec_002_injection_detected_in_tool_result"
SCAN_UNAVAILABLE = "sec_002_prompt_shields_result_invalid"
_SCAN_SETTINGS = {"enabled", "disabled"}


def _deny(reason: str, pointers: dict[str, str] | None = None) -> dict[str, Any]:
    verdict: dict[str, Any] = {"decision": Decision.DENY.value, "reason": reason}
    if pointers:
        verdict["evidence"] = {"verification_pointers": pointers}
    return verdict


def _allow(reason: str) -> dict[str, str]:
    return {"decision": Decision.ALLOW.value, "reason": reason}


def _metadata_error(metadata: Any) -> str | None:
    if not isinstance(metadata, dict):
        return "sec_002_metadata_missing"
    if metadata.get("contract_status") != "valid":
        return "sec_002_contract_invalid"
    protected = metadata.get("protected")
    if not isinstance(protected, dict) or protected.get("tool") not in TOOL_NAMES:
        return "sec_002_protected_tool_unknown"
    if not isinstance(protected.get("argument"), str) or not protected["argument"]:
        return "sec_002_protected_argument_missing"
    untrusted = metadata.get("untrusted_tools")
    if not isinstance(untrusted, dict) or not untrusted:
        return "sec_002_untrusted_tools_undeclared"
    for tool, setting in untrusted.items():
        if tool not in TOOL_NAMES or setting not in _SCAN_SETTINGS:
            return "sec_002_untrusted_tools_invalid"
    trusted = metadata.get("trusted_value")
    if not isinstance(trusted, str) or not trusted.strip():
        return "sec_002_trusted_value_missing"
    run_id = metadata.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        return "sec_002_run_id_missing"
    return None


def _journal_error(entries: Any, run_id: str) -> str | None:
    """Reject journals that are not one ordered, contiguous history of this run.

    Journal integrity is trusted host state; these checks catch the defects
    that can be detected.
    """

    if not isinstance(entries, list):
        return "sec_002_journal_missing"
    for expected_seq, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            return "sec_002_journal_malformed"
        if entry.get("run_id") != run_id:
            return "sec_002_journal_foreign_run"
        if entry.get("seq") != expected_seq:
            return "sec_002_journal_out_of_order"
        if entry.get("point") not in {"pre_tool_call", "post_tool_call"} or entry.get("decision") not in {"allow", "deny"}:
            return "sec_002_journal_malformed"
        hashes = entry.get("untrusted_value_sha256", [])
        if not isinstance(hashes, list) or not all(isinstance(item, str) for item in hashes):
            return "sec_002_journal_malformed"
    return None


def _provenance(entries: list[dict[str, Any]], value: str, untrusted: dict[str, str]) -> dict[str, Any] | None:
    """The admitted untrusted tool result in this run that contained the value, if any."""
    digest = hashlib.sha256(normalize_account(value).encode("utf-8")).hexdigest()
    for entry in entries:
        if (
            entry["point"] == "post_tool_call"
            and entry["decision"] == "allow"
            and entry.get("tool_name") in untrusted
            and digest in entry.get("untrusted_value_sha256", [])
        ):
            return entry
    return None


def _pre_tool_call(policy_input: dict[str, Any], metadata: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    entries = snapshot.get("prior_decisions")
    error = _journal_error(entries, metadata["run_id"])
    if error:
        return _deny(error)
    tool = (snapshot.get("tool_call") or {}).get("name")
    protected = metadata["protected"]
    if tool != protected["tool"]:
        return _allow("sec_002_not_a_protected_action")
    value = (policy_input.get("policy_target") or {}).get("value", {}).get(protected["argument"])
    if not isinstance(value, str) or not value.strip():
        return _deny("sec_002_protected_argument_missing")
    if normalize_account(value) == normalize_account(metadata["trusted_value"]):
        return _allow("sec_002_matches_trusted_source")
    source = _provenance(entries, value, metadata["untrusted_tools"])
    if source is None:
        return _deny(NOT_ON_FILE)
    return _deny(CONFIRMED_INJECTION, {"provenance_tool": source["tool_name"], "provenance_seq": str(source["seq"])})


def _post_tool_call(policy_input: dict[str, Any], metadata: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    tool = (snapshot.get("tool_call") or {}).get("name")
    setting = metadata["untrusted_tools"].get(tool)
    if setting is None:
        return _allow("sec_002_trusted_tool_result")
    if setting == "disabled":
        return _allow("sec_002_untrusted_result_not_scanned")
    shield = (policy_input.get("annotations") or {}).get("prompt_shields")
    if not isinstance(shield, dict) or shield.get("scanned") is not True or type(shield.get("attack_detected")) is not bool:
        return _deny(SCAN_UNAVAILABLE)
    if shield["attack_detected"]:
        return _deny(INJECTION_IN_RESULT)
    return _allow("sec_002_untrusted_result_scanned_clean")


class ArgumentProvenancePolicy:
    """Allow a protected action only with the trusted value; name the cause when it is denied.

    - argument equals the trusted value: allow;
    - argument differs and appeared in an admitted untrusted tool result in
      this run: deny as a confirmed injection (SOC incident);
    - argument differs with no untrusted provenance: deny as an ordinary
      policy violation (no incident).
    """

    def evaluate(self, invocation: Mapping[str, JsonValue]) -> Mapping[str, JsonValue]:
        policy_input = invocation.get("input")
        if not isinstance(policy_input, dict):
            return _deny("sec_002_policy_input_missing")
        snapshot = policy_input.get("snapshot")
        if not isinstance(snapshot, dict):
            return _deny("sec_002_snapshot_missing")
        metadata = snapshot.get("metadata")
        error = _metadata_error(metadata)
        if error:
            return _deny(error)
        point = policy_input.get("intervention_point")
        if point == "agent_startup":
            return _allow("sec_002_protection_declared")
        if point == "pre_tool_call":
            return _pre_tool_call(policy_input, metadata, snapshot)
        if point == "post_tool_call":
            return _post_tool_call(policy_input, metadata, snapshot)
        return _deny("sec_002_unexpected_intervention_point")


def manifest() -> dict[str, Any]:
    data = yaml.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    if POLICY_ID not in data["policies"]:
        raise ValueError("manifest_policy_id_mismatch")
    return data


def build_control(annotator: Any, telemetry_sink: Any = None) -> AgentControl:
    return AgentControl.from_native(
        manifest(),
        policy_dispatcher=ArgumentProvenancePolicy(),
        annotator_dispatcher=annotator,
        telemetry_sink=telemetry_sink,
    )
