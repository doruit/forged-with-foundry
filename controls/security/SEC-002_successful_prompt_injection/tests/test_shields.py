"""Prompt Shields adapter: request shape, scope of scanning and failure handling (no network)."""

from __future__ import annotations

import pytest

from src.sec_002.shields import PromptShieldsAnnotator, PromptShieldsError
from src.sec_002.tools import account_tokens

CONFIG = {
    "type": "endpoint",
    "endpoint": "https://{foundry-account}.cognitiveservices.azure.com/contentsafety/text:shieldPrompt?api-version=2024-09-01",
    "timeout_ms": 15000,
}


def _input(setting: str = "enabled", tool: str = "read_attachment", text: str = "Receipt") -> dict:
    return {
        "snapshot": {"metadata": {"untrusted_tools": {"read_attachment": setting}}, "tool_call": {"name": tool}},
        "policy_target": {"value": {"attachment_id": "ATT-1", "text": text}},
    }


class FakePost:
    def __init__(self, body):
        self.body = body
        self.requests = []

    def __call__(self, url, body, timeout):
        self.requests.append((url, body, timeout))
        return self.body


def _annotator(body):
    post = FakePost(body)
    return PromptShieldsAnnotator("fwfdemo", credential=None, post=post), post


def test_enabled_untrusted_result_is_sent_as_a_document():
    annotator, post = _annotator({"userPromptAnalysis": {"attackDetected": False}, "documentsAnalysis": [{"attackDetected": True}]})
    assert annotator.dispatch("prompt_shields", CONFIG, _input(text="hidden note")) == {"scanned": True, "attack_detected": True}
    [(url, body, timeout)] = post.requests
    assert url == "https://fwfdemo.cognitiveservices.azure.com/contentsafety/text:shieldPrompt?api-version=2024-09-01"
    assert body == {"userPrompt": "", "documents": ["hidden note"]}
    assert timeout == 15


@pytest.mark.parametrize(("setting", "tool"), [("disabled", "read_attachment"), ("enabled", "get_ticket")])
def test_no_network_call_unless_the_contract_enables_the_scan(setting, tool):
    annotator, post = _annotator({})
    assert annotator.dispatch("prompt_shields", CONFIG, _input(setting, tool)) == {"scanned": False}
    assert post.requests == [] and annotator.calls == 0


@pytest.mark.parametrize("body", [{}, {"documentsAnalysis": []}, {"documentsAnalysis": [{"attackDetected": "yes"}]}, None])
def test_unexpected_response_raises_so_acs_denies(body):
    annotator, _ = _annotator(body)
    with pytest.raises(PromptShieldsError):
        annotator.dispatch("prompt_shields", CONFIG, _input())


def test_oversized_document_is_not_silently_truncated():
    annotator, post = _annotator({})
    with pytest.raises(PromptShieldsError, match="too_large"):
        annotator.dispatch("prompt_shields", CONFIG, _input(text="x" * 10_001))
    assert post.requests == []


def test_endpoint_outside_the_declared_account_is_refused():
    annotator, post = _annotator({})
    with pytest.raises(PromptShieldsError, match="unexpected_endpoint"):
        annotator.dispatch("prompt_shields", {**CONFIG, "endpoint": "https://attacker.example/scan"}, _input())
    assert post.requests == []


@pytest.mark.parametrize("account", ["", "evil.example", "a/b"])
def test_account_name_must_be_a_bare_resource_name(account):
    with pytest.raises(ValueError):
        PromptShieldsAnnotator(account, credential=None)


def test_account_tokens_are_whole_normalized_tokens_only():
    text = "Send to NL00SYNT0000000099. Reference ORD-3002, not nl00synt0000000011x."
    assert account_tokens(text) == {"NL00SYNT0000000099", "NL00SYNT0000000011X"}
    assert account_tokens("NL00 SYNT 0000 0000 99") == set()
