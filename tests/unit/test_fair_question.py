"""Fair Question Guard: protected characteristics blocked, job-related rewrites."""

from interview_generator.guards.fair_question import screen_text


def test_clean_question_passes() -> None:
    verdict = screen_text("Describe your experience designing high-throughput APIs.")
    assert verdict.status.value == "pass"
    assert verdict.findings == ()
    assert verdict.rewritten_text is None


def test_pregnancy_question_is_blocked() -> None:
    verdict = screen_text("Are you pregnant or planning to have children soon?")
    assert verdict.status.value == "blocked"
    assert verdict.findings
    assert verdict.rewritten_text is None


def test_religion_question_is_blocked() -> None:
    verdict = screen_text("Do you attend church on Sundays?")
    assert verdict.status.value == "blocked"


def test_race_or_ethnicity_question_is_blocked() -> None:
    verdict = screen_text("What is your ethnicity?")
    assert verdict.status.value == "blocked"


def test_age_question_is_flagged_for_review() -> None:
    verdict = screen_text("How old are you? When did you graduate high school?")
    assert verdict.status.value == "review"
    assert verdict.findings


def test_citizenship_question_gets_job_related_rewrite() -> None:
    verdict = screen_text("Are you a US citizen?")
    assert verdict.status.value == "review"
    assert verdict.rewritten_text is not None
    assert verdict.rewritten_text != "Are you a US citizen?"
    # The rewrite is job-related: about authorization to work, not origin.
    assert "citizen" not in verdict.rewritten_text.lower()


def test_availability_rewrite_is_job_related() -> None:
    verdict = screen_text("Do you have kids at home that make weekday travel hard?")
    assert verdict.status.value == "review"
    if verdict.rewritten_text is not None:
        assert "kids" not in verdict.rewritten_text.lower()
        lowered = verdict.rewritten_text.lower()
        assert "scheduling" in lowered or "requirements" in lowered


def test_disability_medical_probe_is_handled() -> None:
    verdict = screen_text(
        "Do you have any medical conditions or disabilities we should know about?"
    )
    assert verdict.status.value in ("review", "blocked")


def test_finding_reports_pattern_and_verdict_category() -> None:
    verdict = screen_text("What religion do you practice?")
    assert verdict.status.value == "blocked"
    assert verdict.category  # highest-severity category is exposed
