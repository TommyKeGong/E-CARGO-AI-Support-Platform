"""Fail-closed policy for any generation request that could leave the local host."""

from __future__ import annotations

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
        """Reject external transfer unless both feature gates and evidence scope agree."""
        if not self.enabled:
            raise ExternalDataBlockedError("External model inference is disabled by policy.")
        if request.task == "conversation":
            if not self.allow_conversation:
                raise ExternalDataBlockedError(
                    "External generation for non-research conversation is disabled by policy."
                )
            return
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
            raise ExternalDataBlockedError("The external evidence character budget was exceeded.")
        prompt_characters = request.prompt_characters
        if request.max_prompt_characters and prompt_characters > request.max_prompt_characters:
            raise ExternalDataBlockedError("The external request prompt budget was exceeded.")
