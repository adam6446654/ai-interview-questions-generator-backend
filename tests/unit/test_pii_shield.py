"""Resume PII shield: contact data must not survive minimization."""

from interview_generator.pii.shield import minimize_resume


def test_email_is_removed() -> None:
    result = minimize_resume("Reach me at jane@example.com anytime.")
    assert "jane@example.com" not in result.text
    assert result.removed_counts.get("email") == 1


def test_phone_numbers_are_removed() -> None:
    for phone in ("+1 555 123 4567", "555-123-4567"):
        result = minimize_resume(f"Call {phone} after 5pm.")
        assert "555" not in result.text.replace("555-1", "") or phone not in result.text
        assert phone not in result.text


def test_urls_and_handles_are_removed() -> None:
    result = minimize_resume("Portfolio https://janedoe.dev and github.com/janedoe.")
    assert "janedoe.dev" not in result.text
    assert "github.com/janedoe" not in result.text


def test_street_addresses_are_removed() -> None:
    result = minimize_resume("Lives at 123 Main Street, Springfield.")
    assert "123 Main Street" not in result.text


def test_contact_labels_are_removed() -> None:
    result = minimize_resume("Contact: jane@example.com")
    assert "jane@example.com" not in result.text
    assert result.total_removed >= 1


def test_clean_resume_is_unchanged() -> None:
    text = "Six years of Python experience building FastAPI services."
    result = minimize_resume(text)
    assert result.text == text
    assert result.removed_counts == {}
    assert result.total_removed == 0


def test_counts_summarize_every_removal() -> None:
    result = minimize_resume(
        "Email jane@example.com, phone +1 555 123 4567, site https://j.dev, handle @janedoe."
    )
    assert result.total_removed >= 4
    assert all(count >= 1 for count in result.removed_counts.values())


def test_redaction_marker_is_used() -> None:
    result = minimize_resume("Email jane@example.com for details.")
    assert "[redacted]" in result.text
