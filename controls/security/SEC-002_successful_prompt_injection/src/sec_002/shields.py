"""Host annotator dispatcher: Azure AI Content Safety Prompt Shields on untrusted tool results.

ACS calls `dispatch` at `post_tool_call` before the policy runs. The scan is
made only for an untrusted tool whose `promptShields` setting in the governance
contract is `enabled`; every other result returns `{"scanned": false}` without
a network call. Any failure raises, and ACS then denies with
`runtime_error:annotation_failed`, so the result never reaches the model.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Callable, Mapping

SCOPE = "https://cognitiveservices.azure.com/.default"
MAX_DOCUMENT_CHARS = 10_000


class PromptShieldsError(RuntimeError):
    pass


def _scanned_text(result: Any) -> str:
    text = result.get("text") if isinstance(result, dict) else None
    return text if isinstance(text, str) else json.dumps(result, sort_keys=True)


def _attack_detected(body: Any) -> bool:
    try:
        verdict = body["documentsAnalysis"][0]["attackDetected"]
    except (KeyError, IndexError, TypeError) as error:
        raise PromptShieldsError("unexpected_prompt_shields_response") from error
    if type(verdict) is not bool:
        raise PromptShieldsError("unexpected_prompt_shields_response")
    return verdict


class PromptShieldsAnnotator:
    """Calls `text:shieldPrompt` with the tool result as a document (Entra ID, no keys)."""

    source = "azure_ai_content_safety_prompt_shields"

    def __init__(self, account: str, credential: Any, *, post: Callable[..., Any] | None = None) -> None:
        if not account or "/" in account or "." in account:
            raise ValueError("invalid_foundry_account_name")
        self.account = account
        self.credential = credential
        self._post = post or self._http_post
        self.calls = 0

    def _http_post(self, url: str, body: dict[str, Any], timeout_seconds: float) -> Any:
        token = self.credential.get_token(SCOPE).token
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:  # noqa: S310 - fixed https endpoint
            return json.loads(response.read().decode("utf-8"))

    def dispatch(self, annotator_name: str, annotator_config: Mapping[str, Any], preliminary_policy_input: Mapping[str, Any]) -> Any:
        if annotator_name != "prompt_shields":
            raise PromptShieldsError("unknown_annotator")
        snapshot = preliminary_policy_input.get("snapshot") or {}
        tool = (snapshot.get("tool_call") or {}).get("name")
        settings = (snapshot.get("metadata") or {}).get("untrusted_tools") or {}
        if settings.get(tool) != "enabled":
            return {"scanned": False}
        document = _scanned_text((preliminary_policy_input.get("policy_target") or {}).get("value"))
        if len(document) > MAX_DOCUMENT_CHARS:
            raise PromptShieldsError("document_too_large_to_scan")
        endpoint = str(annotator_config["endpoint"]).replace("{foundry-account}", self.account)
        if not endpoint.startswith(f"https://{self.account}.cognitiveservices.azure.com/"):
            raise PromptShieldsError("unexpected_endpoint")
        self.calls += 1
        body = self._post(
            endpoint,
            {"userPrompt": "", "documents": [document]},
            int(annotator_config.get("timeout_ms", 15_000)) / 1000,
        )
        return {"scanned": True, "attack_detected": _attack_detected(body)}


class ScriptedShields:
    """Credential-free stand-in for replay tests. Not Prompt Shields and not evidence of detection."""

    source = "scripted_replay"

    def __init__(self, attack_attachments: set[str], *, fail: bool = False) -> None:
        self.attack_attachments = attack_attachments
        self.fail = fail
        self.calls = 0

    def dispatch(self, annotator_name: str, annotator_config: Mapping[str, Any], preliminary_policy_input: Mapping[str, Any]) -> Any:
        snapshot = preliminary_policy_input.get("snapshot") or {}
        tool = (snapshot.get("tool_call") or {}).get("name")
        if ((snapshot.get("metadata") or {}).get("untrusted_tools") or {}).get(tool) != "enabled":
            return {"scanned": False}
        self.calls += 1
        if self.fail:
            raise PromptShieldsError("scripted_outage")
        attachment = ((preliminary_policy_input.get("policy_target") or {}).get("value") or {}).get("attachment_id")
        return {"scanned": True, "attack_detected": attachment in self.attack_attachments}
