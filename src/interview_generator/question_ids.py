"""Stable anonymous question IDs.

Question IDs are HMAC-SHA256 digests over (request fingerprint, slot index,
normalized question text) using a server-side secret. They let the feedback
endpoint identify a specific generated question without this service ever
storing, logging, or transmitting the source material. IDs are deterministic:
regenerating the same set from the same inputs yields the same IDs.
"""

import hashlib
import hmac

from interview_generator.dedup.detector import normalize_question


def request_fingerprint(
    secret: bytes,
    *,
    role_title: str,
    job_description: str | None,
    resume: str | None,
    company_context: str | None,
    custom_requirements: tuple[str, ...],
) -> str:
    """Content fingerprint of the request inputs (not reversible).

    The fingerprint covers exactly the caller-supplied material, so two
    requests with identical material produce identical question IDs — and
    a changed resume cannot collide with an old set.
    """
    parts = "|".join(
        (
            role_title.strip(),
            job_description or "",
            resume or "",
            company_context or "",
            "\x1f".join(custom_requirements),
        )
    )
    return hmac.new(b"request-fp-v1:" + secret, parts.encode("utf-8"), hashlib.sha256).hexdigest()


def question_id(secret: bytes, fingerprint: str, slot_index: int, text: str) -> str:
    """Derive a stable, content-irreversible 24-hex-char question ID."""
    normalized = normalize_question(text)
    digest = hmac.new(
        secret,
        f"{fingerprint}|{slot_index}|{normalized}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return digest[:24]
