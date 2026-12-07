"""The runtime reads the same validated contract; anything else fails closed at startup."""

from __future__ import annotations

from pathlib import Path

from src.sec_002.contract import contract_path, load_declaration


def test_shipped_workloads_differ_only_in_the_prompt_shields_setting():
    before, after = load_declaration(contract_path("unpatched")), load_declaration(contract_path("patched"))
    assert (before.status, after.status) == ("valid", "valid")
    assert before.protected == after.protected == {
        "tool": "issue_refund",
        "argument": "destination_account",
        "trusted_source": "crm_account_on_file",
    }
    assert (before.untrusted_tools, after.untrusted_tools) == ({"read_attachment": "disabled"}, {"read_attachment": "enabled"})


def _write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / ".fwf" / "agents" / "sec-002-refund-desk" / "governance.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(body, encoding="utf-8")
    return path


def test_missing_contract_is_unreadable(tmp_path):
    assert load_declaration(tmp_path / "absent.yaml").status == "unreadable"


def test_duplicate_untrusted_tool_is_invalid(tmp_path):
    body = contract_path("unpatched").read_text(encoding="utf-8").replace(
        "            promptShields: disabled\n",
        "            promptShields: disabled\n          - tool: read_attachment\n            promptShields: enabled\n",
    )
    assert load_declaration(_write(tmp_path, body)).status == "invalid"


def test_missing_prompt_shields_setting_is_invalid(tmp_path):
    body = contract_path("unpatched").read_text(encoding="utf-8").replace("            promptShields: disabled\n", "")
    assert load_declaration(_write(tmp_path, body)).status == "invalid"
