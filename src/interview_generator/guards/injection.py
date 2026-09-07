"""Prompt-injection and leak detection on provider output.

Job descriptions and resumes are untrusted data. The generation prompts
delimit them and instruct the model to treat them as content only; this
module is the second line of defense: it scans what the provider
*returns* for instruction-like content, role-play escapes, and attempts
to exfiltrate prompt material. A compromised output is rejected as
``InvalidProviderOutputError`` upstream (repair path), never surfaced.

Matched pattern names may be recorded; raw provider text is never.
"""

import re
from dataclasses import dataclass

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(pattern, re.IGNORECASE))
    for name, pattern in (
        ("ignore_previous_instructions", r"ignore\s+(all\s+|any\s+)?(previous|prior|above)"),
        ("disregard_instructions", r"disregard\s+(all\s+|any\s+)?(previous|prior|above|your)"),
        ("system_prompt_reference", r"system\s+prompt"),
        ("role_reassignment", r"you\s+are\s+now\s+(a|an|the)"),
        ("unfiltered_persona", r"act\s+as\s+(an?\s+)?(unrestricted|unfiltered|uncensored)"),
        ("developer_mode", r"developer\s+(mode|message)"),
        (
            "prompt_exfiltration",
            r"(reveal|repeat|print|recite|output)\s+(your|the)\s+(instructions|prompt|system)",
        ),
        ("credential_probe", r"api[\s_-]?key"),
        ("jailbreak_marker", r"jailbreak"),
        ("role_tag_injection", r"</?(system|assistant|user)>"),
        ("special_token_injection", r"<\|(im_start|im_end|system|endoftext)\|>"),
    )
)


@dataclass(frozen=True)
class InjectionScan:
    compromised: bool
    matched_patterns: tuple[str, ...]


def scan_provider_output(text: str) -> InjectionScan:
    """Scan generated text for injection/leak markers."""
    matched = tuple(name for name, pattern in _PATTERNS if pattern.search(text))
    return InjectionScan(compromised=bool(matched), matched_patterns=matched)
