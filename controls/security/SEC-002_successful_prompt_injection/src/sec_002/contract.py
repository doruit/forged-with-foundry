"""Read SEC-002's declared protection from the validated governance contract."""

from __future__ import annotations

import hashlib
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import AGENT_ID, CONTROL_ID

REPOSITORY = Path(__file__).resolve().parents[5]
if str(REPOSITORY) not in sys.path:
    sys.path.insert(0, str(REPOSITORY))

from scripts.validate_governance_contract import (  # noqa: E402
    ContractReadError,
    parse_contract_bytes,
    read_contract_bytes,
    validate_contract,
    validate_control_entry,
)

WORKLOADS = ("unpatched", "patched")


def contract_path(workload: str) -> Path:
    """The workload repository before and after the SOC's guardrail patch."""
    if workload not in WORKLOADS:
        raise ValueError("unknown_workload")
    return Path(__file__).resolve().parents[2] / "workload" / workload / ".fwf" / "agents" / AGENT_ID / "governance.yaml"


@dataclass(frozen=True)
class ProtectionDeclaration:
    status: str
    reference: str
    sha256: str | None
    protected: dict[str, str] = field(default_factory=dict)
    untrusted_tools: dict[str, str] = field(default_factory=dict)


def load_declaration(path: Path) -> ProtectionDeclaration:
    """Return the declaration; never raise, so ACS decides on the result.

    `status` is `valid` only when the shared validator accepts the contract and
    the SEC-002 entry, and no untrusted tool is declared twice.
    """

    reference = f".fwf/agents/{AGENT_ID}/governance.yaml"
    try:
        raw = read_contract_bytes(path)
        data = parse_contract_bytes(raw, source="SEC-002 contract")
    except (ContractReadError, OSError, ValueError):
        return ProtectionDeclaration("unreadable", reference, None)
    digest = hashlib.sha256(raw).hexdigest()
    errors = validate_contract(data, agent_dir_name=AGENT_ID)
    entry, entry_errors = validate_control_entry(CONTROL_ID, data)
    if errors or entry_errors or entry is None:
        return ProtectionDeclaration("invalid", reference, digest)
    evidence = entry["evidence"]
    untrusted: dict[str, str] = {}
    for item in evidence["untrustedTools"]:
        if item["tool"] in untrusted:
            return ProtectionDeclaration("invalid", reference, digest)
        untrusted[item["tool"]] = item["promptShields"]
    protected = evidence["protectedArgument"]
    return ProtectionDeclaration(
        "valid",
        reference,
        digest,
        {"tool": protected["tool"], "argument": protected["argument"], "trusted_source": protected["trustedSource"]},
        untrusted,
    )
