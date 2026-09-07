"""Evidence spans: stable IDs, kinds, offsets, truncation."""

from interview_generator.schemas.enums import Provenance
from interview_generator.sources.spans import build_spans


def test_span_ids_are_numbered_and_stable() -> None:
    spans = build_spans(
        job_description="Design the payments API. Own the on-call rotation.",
        resume="Built FastAPI services.",
        company_context="Acme Corp builds payments.",
        custom_requirements=("Focus on trade-offs.", "Probe SQL depth."),
    )
    jd = spans.ids_of_kind(Provenance.JOB_DESCRIPTION)
    resume = spans.ids_of_kind(Provenance.RESUME)
    # company_context and custom requirements share the USER_SUPPLIED kind;
    # the ID prefix is what distinguishes them.
    company = [i for i in spans.ids_of_kind(Provenance.USER_SUPPLIED) if i.startswith("COMPANY")]
    assert jd == ["JD-001", "JD-002"]
    assert resume == ["RESUME-001"]
    assert company == ["COMPANY-001"]
    reqctx = [s.id for s in spans.spans if s.id.startswith("REQCTX-")]
    assert reqctx == ["REQCTX-001", "REQCTX-002"]


def test_custom_requirements_get_dedicated_spans() -> None:
    spans = build_spans(
        job_description=None,
        resume=None,
        company_context=None,
        custom_requirements=("Probe distributed systems trade-offs.",),
    )
    span = spans.by_id("REQCTX-001")
    assert span is not None
    assert span.kind is Provenance.USER_SUPPLIED
    assert "distributed systems" in span.text


def test_offsets_slice_the_original_text() -> None:
    text = "First sentence about APIs. Second sentence about databases."
    spans = build_spans(
        job_description=text, resume=None, company_context=None, custom_requirements=()
    )
    first = spans.by_id("JD-001")
    second = spans.by_id("JD-002")
    assert first is not None and second is not None
    assert text[first.start : first.end] == "First sentence about APIs."
    assert text[second.start : second.end] == "Second sentence about databases."


def test_long_sentences_are_truncated() -> None:
    spans = build_spans(
        job_description="Word " * 300 + ".",
        resume=None,
        company_context=None,
        custom_requirements=(),
    )
    span = spans.by_id("JD-001")
    assert span is not None
    assert len(span.text) <= 600
    assert span.end > span.start


def test_missing_sources_produce_no_spans() -> None:
    spans = build_spans(
        job_description=None, resume=None, company_context=None, custom_requirements=()
    )
    assert len(spans) == 0


def test_company_context_is_user_supplied_provenance() -> None:
    spans = build_spans(
        job_description=None,
        resume=None,
        company_context="Acme Corp builds payments.",
        custom_requirements=(),
    )
    span = spans.by_id("COMPANY-001")
    assert span is not None
    assert span.kind is Provenance.USER_SUPPLIED
