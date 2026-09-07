"""Resume Privacy Shield: deterministic PII minimization before any LLM call.

Resumes routinely carry contact details that question generation never
needs. Everything redacted here would otherwise be shipped to the
provider; redacted values are neither returned to the caller nor logged.
Job-relevant content (employment history, skills, achievements,
education, certifications) is retained untouched.
"""

import re
from dataclasses import dataclass

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(
    r"(?<![\w-])(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?)?\d{3}[\s.-]?\d{3,4}(?:[\s.-]?\d{2,4})?"
    r"(?![\w-])"
)
_URL = re.compile(
    r"https?://\S+"
    r"|www\.\S+"
    # Bare domains with paths, e.g. github.com/janedoe — TLD whitelist keeps
    # ordinary sentences (and version numbers) out.
    r"|\b(?:[A-Za-z0-9-]+\.)+(?:com|net|org|dev|io|co|me|ai|edu|gov|app|xyz|info|biz)"
    r"(?:/[^\s]*)?"
)
_HANDLE = re.compile(r"(?<![\w@.])@[A-Za-z0-9_]{3,30}")
# A street address either leads its own line (with any trailing suite/city)
# or appears inline mid-sentence.
_ADDRESS = re.compile(
    r"^\s*\d{1,5}\s+[A-Za-z][A-Za-z .'-]+\s(?:street|st|avenue|ave|road|rd|boulevard|blvd|"
    r"lane|ln|drive|dr|court|ct|way|suite|ste)\b.*$",
    re.IGNORECASE | re.MULTILINE,
)
_ADDRESS_INLINE = re.compile(
    r"\b\d{1,5}\s+[A-Za-z][A-Za-z .'-]*?\s(?:street|st|avenue|ave|road|rd|boulevard|blvd|"
    r"lane|ln|drive|dr|court|ct|way|suite|ste)\b\.?",
    re.IGNORECASE,
)
_CONTACT_LABEL = re.compile(
    r"^\s*(?:phone|tel|mobile|cell|email|e-mail|address|linkedin|github profile|twitter)"
    r"\s*[:\-].*$",
    re.IGNORECASE | re.MULTILINE,
)
_REDACTION = "[redacted]"


@dataclass(frozen=True)
class MinimizedResume:
    text: str
    removed_counts: dict[str, int]

    @property
    def total_removed(self) -> int:
        return sum(self.removed_counts.values())


def _sub_count(pattern: re.Pattern[str], text: str) -> tuple[str, int]:
    count = 0

    def _replace(_match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return _REDACTION

    return pattern.sub(_replace, text), count


def minimize_resume(text: str) -> MinimizedResume:
    """Redact contact PII from resume text, preserving job-relevant content.

    Redaction order matters: labeled contact lines and addresses first,
    then emails (so bare-domain URL matching never fragments one), then
    URLs (before phone matching can mangle them), handles, and finally
    phone numbers.
    """
    counts: dict[str, int] = {}
    for name, pattern in (
        ("contact_label", _CONTACT_LABEL),
        ("address", _ADDRESS),
        ("address", _ADDRESS_INLINE),
        ("email", _EMAIL),
        ("url", _URL),
        ("handle", _HANDLE),
        ("phone", _PHONE),
    ):
        text, count = _sub_count(pattern, text)
        if count:
            counts[name] = count
    return MinimizedResume(text=text, removed_counts=counts)
