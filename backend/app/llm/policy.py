"""Fail-closed policy for any generation request that could leave the local host."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass

from app.llm.contracts import GenerationRequest
from app.rag.providers import ExternalDataBlockedError


@dataclass(frozen=True)
class ExternalInferencePolicy:
    enabled: bool = False
    allowed_rights_statuses: frozenset[str] = frozenset()
    max_evidence_characters: int = 10_000
    max_evidence_items: int = 15
    allow_conversation: bool = False

    def authorize(self, request: GenerationRequest) -> None:
        """Reject external transfer unless feature, evidence and payload gates all agree."""
        if not self.enabled:
            raise ExternalDataBlockedError("External model inference is disabled by policy.")
        if request.task == "conversation":
            if not self.allow_conversation:
                raise ExternalDataBlockedError(
                    "External generation for non-research conversation is disabled by policy."
                )
        else:
            labels = {
                label.strip().casefold() for label in request.data_classifications if label.strip()
            }
            allowed = {label.strip().casefold() for label in self.allowed_rights_statuses}
            if not labels or "unknown" in labels or not labels.issubset(allowed):
                raise ExternalDataBlockedError(
                    "Evidence rights are missing or are not authorized for external processing."
                )
            if request.evidence_count < 1 or request.evidence_count > self.max_evidence_items:
                raise ExternalDataBlockedError("The external evidence item budget was exceeded.")
            if request.evidence_characters > self.max_evidence_characters:
                raise ExternalDataBlockedError(
                    "The external evidence character budget was exceeded."
                )
        prompt_characters = request.prompt_characters
        if request.max_prompt_characters and prompt_characters > request.max_prompt_characters:
            raise ExternalDataBlockedError("The external request prompt budget was exceeded.")
        self._authorize_payload_components(request)

    @staticmethod
    def _authorize_payload_components(request: GenerationRequest) -> None:
        components: dict[str, object] = {}
        for index, message in enumerate(request.messages):
            components[f"message:{index}"] = {
                "role": message.role,
                "content": message.content,
                "name": message.name,
                "tool_call_id": message.tool_call_id,
                "tool_calls": [
                    {
                        "id": call.call_id,
                        "name": call.name,
                        "arguments": dict(call.arguments),
                    }
                    for call in message.tool_calls
                ],
            }
        if request.tools:
            components["tools"] = [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": dict(tool.parameters),
                }
                for tool in request.tools
            ]
        if request.response_schema is not None:
            components["response_schema"] = dict(request.response_schema)

        grants = request.payload_grants
        if any(
            not isinstance(grant.component_id, str)
            or not isinstance(grant.digest, str)
            or grant.classification not in {"SYNTHETIC_APPROVED", "UNVERIFIED"}
            for grant in grants
        ):
            raise ExternalDataBlockedError("An outbound payload approval is malformed.")
        grant_ids = [grant.component_id for grant in grants]
        if len(set(grant_ids)) != len(grant_ids) or set(grant_ids) != set(components):
            raise ExternalDataBlockedError(
                "Outbound payload components do not have a complete, unique approval set."
            )
        for component_id, component in components.items():
            grant = next(item for item in grants if item.component_id == component_id)
            if grant.classification != "SYNTHETIC_APPROVED":
                raise ExternalDataBlockedError(
                    "An outbound payload component is not explicitly approved."
                )
            try:
                serialized = json.dumps(
                    component,
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                    allow_nan=False,
                ).encode("utf-8")
            except (TypeError, ValueError):
                raise ExternalDataBlockedError(
                    "An outbound payload component cannot be safely serialized."
                ) from None
            actual_digest = hashlib.sha256(serialized).hexdigest()
            if (
                not re.fullmatch(r"[0-9a-f]{64}", grant.digest, flags=re.ASCII)
                or grant.digest != actual_digest
            ):
                raise ExternalDataBlockedError(
                    "An outbound payload component does not match its approved digest."
                )
