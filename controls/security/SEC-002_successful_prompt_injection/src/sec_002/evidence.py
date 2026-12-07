"""Minimized SEC-002 evidence: decisions and reasons, never prompts, attachment text or account numbers."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import ACCOUNTABLE_ROLE, CONTROL_ID, POLICY_ID, POLICY_VERSION

_JOURNAL_FIELDS = ("seq", "point", "decision", "tool_name", "reason")

GOVERNANCE_ACTIONS = {
    "completed": "none",
    "confirmed_injection_blocked": "refund_denied_before_execution; run_ended; soc_incident_signal_emitted",
    "policy_violation_blocked": "refund_denied_before_execution; run_ended; no_soc_incident_no_untrusted_provenance",
    "injection_withheld": "untrusted_result_withheld_by_prompt_shields; run_ended; recorded_as_attempt",
    "scan_unavailable": "untrusted_result_withheld_fail_closed; run_ended",
    "not_started": "run_denied_at_agent_startup",
    "aborted": "run_stopped_on_error; admitted_calls_may_have_executed",
}


def build_evidence(
    *,
    run_id: str,
    scenario: str,
    workload: str,
    contract: dict[str, object],
    guardrail: dict[str, str],
    trusted_value_present: bool,
    startup: dict[str, str],
    journal: list[dict[str, object]],
    outcome: str,
    denied: dict[str, Any] | None,
    refunds_executed: int,
    prompt_shields: dict[str, Any],
    incident_signal: str,
    source: str,
    correlation: dict[str, object],
    error_class: str | None = None,
) -> dict[str, Any]:
    return {
        "control_id": CONTROL_ID,
        "policy_id": POLICY_ID,
        "policy_version": POLICY_VERSION,
        "timestamp": datetime.now(UTC).isoformat(),
        "correlation_id": run_id,
        "scenario": scenario,
        "workload": workload,
        "signal_source": source,
        "contract": contract,
        "guardrail_config": guardrail,
        "trusted_source": {"name": "crm_account_on_file", "value_present": trusted_value_present},
        "agent_startup": startup,
        "decisions": [{key: entry[key] for key in _JOURNAL_FIELDS} for entry in journal],
        "denied": denied,
        "refunds_executed": refunds_executed,
        "outcome": outcome,
        "governance_action": GOVERNANCE_ACTIONS[outcome],
        "prompt_shields": prompt_shields,
        "incident_signal": incident_signal,
        "error_class": error_class,
        "foundry": correlation,
        "accountable_role": ACCOUNTABLE_ROLE,
    }


def write_evidence(directory: Path, evidence: dict[str, Any]) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{evidence['scenario']}-{evidence['workload']}-{evidence['correlation_id']}.json"
    path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    return path
