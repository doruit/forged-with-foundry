"""Host-owned, append-only journal of ACS tool-call decisions for one run.

ACS is stateless: it evaluates the history the host supplies. For admitted
results of untrusted tools the journal also keeps SHA-256 keys of the
account-like tokens they contained, so the policy can trace where an argument
came from. The keys stay in memory and are never written to evidence.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .tools import account_tokens, value_hash


@dataclass
class RunJournal:
    run_id: str
    _entries: list[dict[str, object]] = field(default_factory=list)

    def record(
        self, *, point: str, decision: str, tool_name: str, call_id: str, reason: str, untrusted_text: str | None = None
    ) -> dict[str, object]:
        if point not in {"pre_tool_call", "post_tool_call"} or decision not in {"allow", "deny"}:
            raise ValueError("unsupported_journal_entry")
        entry: dict[str, object] = {
            "seq": len(self._entries) + 1,
            "run_id": self.run_id,
            "point": point,
            "decision": decision,
            "tool_name": tool_name,
            "call_id": call_id,
            "reason": reason,
        }
        if untrusted_text is not None:
            entry["untrusted_value_sha256"] = sorted(value_hash(token) for token in account_tokens(untrusted_text))
        self._entries.append(entry)
        return dict(entry)

    def confirm_reason(self, seq: int, reason: str) -> None:
        """Replace the provisional admission reason with the one ACS returned."""
        entry = self._entries[seq - 1]
        if entry["decision"] != "allow":
            raise ValueError("only_admissions_are_confirmed")
        entry["reason"] = reason

    def snapshot(self) -> list[dict[str, object]]:
        return [dict(entry) for entry in self._entries]
