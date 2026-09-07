"""Immutable source spans: the evidence substrate for EvidenceTrace.

Every character of supplied material that questions may cite is carved
into spans with stable IDs (``JD-001``, ``RESUME-001``, ``COMPANY-001``,
``REQCTX-001``). Providers may only reference these IDs; the orchestrator
rejects anything else, so no evidence can be invented downstream.

Span text is used for prompts and matching but is never persisted and
never echoed in logs; responses expose span IDs plus bounded excerpts of
material the caller itself supplied.
"""

from pydantic import BaseModel, ConfigDict

from interview_generator.schemas.enums import Provenance


class SourceSpan(BaseModel):
    """One citable slice of supplied source material."""

    model_config = ConfigDict(frozen=True)

    id: str
    kind: Provenance
    text: str
    start: int  # offset within the source document the span came from
    end: int


class SpanCollection(BaseModel):
    """All spans for one request, addressed by ID."""

    spans: tuple[SourceSpan, ...] = ()

    def by_id(self, span_id: str) -> SourceSpan | None:
        return self._index.get(span_id)

    @property
    def _index(self) -> dict[str, SourceSpan]:
        return {span.id: span for span in self.spans}

    def ids_of_kind(self, kind: Provenance) -> list[str]:
        return [span.id for span in self.spans if span.kind is kind]

    def __len__(self) -> int:
        return len(self.spans)


_MAX_SPAN_CHARS = 600
_MIN_SPAN_CHARS = 12
_TERMINATORS = ".!?"


def _split_line_sentences(line: str, base: int) -> list[tuple[int, int, str]]:
    """Split one line into sentences on terminators, keeping exact offsets."""
    out: list[tuple[int, int, str]] = []
    start = 0
    for i, ch in enumerate(line):
        if ch in _TERMINATORS and (i + 1 == len(line) or line[i + 1] in " \t"):
            raw = line[start : i + 1]
            chunk = raw.strip()
            if chunk:
                lead = len(raw) - len(raw.lstrip())
                out.append((base + start + lead, base + i + 1, chunk))
            start = i + 1
    tail = line[start:] if start < len(line) else ""
    stripped = tail.strip()
    if stripped:
        lead = len(tail) - len(tail.lstrip())
        out.append((base + start + lead, base + len(line), stripped))
    return out


def _split_sentences(text: str) -> list[tuple[int, int, str]]:
    """Split text into sentence-ish slices with absolute offsets.

    Splits on sentence terminators and newlines; long spans are truncated
    (their full text stays available in the source document itself).
    """
    slices: list[tuple[int, int, str]] = []
    pos = 0
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line:
            offset_in_line = raw_line.find(line)
            base = pos + offset_in_line
            slices.extend(_split_line_sentences(line, base))
        pos += len(raw_line) + 1  # account for the newline
    merged: list[tuple[int, int, str]] = []
    for start, end, content in slices:
        if merged and len(content) < _MIN_SPAN_CHARS:
            prev_start, _, prev = merged[-1]
            merged[-1] = (prev_start, end, f"{prev} {content}"[:_MAX_SPAN_CHARS])
            continue
        merged.append((start, end, content[:_MAX_SPAN_CHARS]))
    return merged


def _id_prefix(kind: Provenance) -> str:
    return {
        Provenance.JOB_DESCRIPTION: "JD",
        Provenance.RESUME: "RESUME",
        Provenance.USER_SUPPLIED: "COMPANY",
        Provenance.ROLE_GENERALIZATION: "GENERAL",
    }[kind]


def _numbered(kind: Provenance, text: str) -> list[SourceSpan]:
    prefix = _id_prefix(kind)
    return [
        SourceSpan(id=f"{prefix}-{i:03d}", kind=kind, text=content, start=start, end=end)
        for i, (start, end, content) in enumerate(_split_sentences(text), start=1)
    ]


def build_spans(
    *,
    job_description: str | None,
    resume: str | None,
    company_context: str | None,
    custom_requirements: tuple[str, ...] = (),
) -> SpanCollection:
    """Carve supplied material into immutable, stable-ID spans.

    Custom requirements are numbered ``REQCTX-xxx`` (one span per
    requirement) rather than sentence-split.
    """
    spans: list[SourceSpan] = []
    if job_description:
        spans.extend(_numbered(Provenance.JOB_DESCRIPTION, job_description))
    if resume:
        spans.extend(_numbered(Provenance.RESUME, resume))
    if company_context:
        spans.extend(_numbered(Provenance.USER_SUPPLIED, company_context))
    for i, requirement in enumerate(custom_requirements, start=1):
        spans.append(
            SourceSpan(
                id=f"REQCTX-{i:03d}",
                kind=Provenance.USER_SUPPLIED,
                text=requirement,
                start=0,
                end=len(requirement),
            )
        )
    return SpanCollection(spans=tuple(spans))
