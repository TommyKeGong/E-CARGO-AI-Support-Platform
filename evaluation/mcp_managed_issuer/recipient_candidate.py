"""Experimental in-process candidate only; no listener or operator config loader."""

from functools import partial

from app.evidence.candidate_runtime import SafeEvidenceService, _reader_preflight
from app.evidence.issuer_introspection import IntrospectionVerifier
from app.evidence.protected import protected_app
from app.evidence.receipts import add_receipts
from app.evidence.recipient_access import RecipientSQLRepository, context_from_verified


def build_recipient_introspection_candidate(
    *, verifier, engine, reader_role, enabled=False, recipient_profile=None
):
    """No principal-only fallback; SQL and recipient resolver are mandatory."""
    if (
        enabled is not True
        or recipient_profile != "recipient-bound-v1"
        or type(verifier) is not IntrospectionVerifier
        or not verifier._enabled
        or engine.dialect.name != "postgresql"
    ):
        raise ValueError(
            "Explicit managed issuer and recipient-bound PostgreSQL required"
        )
    _reader_preflight(engine, reader_role, recipient_bound=True)
    repository = RecipientSQLRepository(engine)
    resolver = partial(context_from_verified, policy=verifier.policy)
    service = SafeEvidenceService(
        repository, retrieval_mode="bm25", receipt_resource=verifier.policy.resource
    )
    app = protected_app(service, verifier, access_context=resolver)
    add_receipts(app, service, verifier.policy.resource, access_context=resolver)
    return app
