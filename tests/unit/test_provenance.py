"""Company Hallucination Guard: claims must trace to supplied material."""

from tests.testing_stubs import make_spans

from interview_generator.guards.provenance import check_company_claims


def test_claims_traced_to_supplied_context_pass() -> None:
    spans = make_spans()  # company context mentions Acme Corp, payments, Berlin, 2015
    verdict = check_company_claims(
        "How would you help Acme Corp keep improving its payment infrastructure?",
        spans,
    )
    assert verdict.ok
    assert verdict.unsupported_terms == ()


def test_generic_references_are_allowed() -> None:
    spans = make_spans()
    verdict = check_company_claims(
        "How would you collaborate with your team and the wider company here?",
        spans,
    )
    assert verdict.ok


def test_invented_proper_noun_is_rejected() -> None:
    spans = make_spans()
    verdict = check_company_claims(
        "How would you improve the Zylo platform for our customers?",
        spans,
    )
    assert not verdict.ok
    assert "Zylo" in verdict.unsupported_terms


def test_invented_possessive_claim_is_rejected() -> None:
    spans = make_spans()
    verdict = check_company_claims(
        "What experience would you bring to your Nimbus migration project?",
        spans,
    )
    assert not verdict.ok
    assert any("nimbus" in term.lower() for term in verdict.unsupported_terms)


def test_sentence_initial_capitalization_is_not_a_violation() -> None:
    spans = make_spans()
    verdict = check_company_claims("Tell me about a project you led end to end.", spans)
    assert verdict.ok


def test_no_company_context_means_claims_about_it_fail() -> None:
    spans = build_empty_spans()
    verdict = check_company_claims("How would you improve Zylo's billing stack?", spans)
    assert not verdict.ok
    assert any("zylo" in term.lower() for term in verdict.unsupported_terms)


def build_empty_spans():
    from interview_generator.sources.spans import build_spans

    return build_spans(
        job_description=None, resume=None, company_context=None, custom_requirements=()
    )
