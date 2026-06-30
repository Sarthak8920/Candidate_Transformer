from cdt.models import CandidateProfile, Skill
from cdt.project import OutputConfig, FieldConfig, project


def _sample_profile():
    return CandidateProfile(
        candidate_id="abc-123",
        full_name="Test Person",
        emails=["test@example.com"],
        phones=["+919876543210"],
        skills=[Skill(name="JS", confidence=0.7, sources=["notes:n1.txt"])],
        overall_confidence=0.8,
    )


def test_subset_fields_projection():
    config = OutputConfig(fields=[FieldConfig(path="full_name", from_="full_name")], include_confidence=False)
    result = project(_sample_profile(), config)
    assert result == {"full_name": "Test Person"}


def test_rename_and_index_projection():
    config = OutputConfig(fields=[FieldConfig(path="primary_email", from_="emails[0]")], include_confidence=False)
    result = project(_sample_profile(), config)
    assert result["primary_email"] == "test@example.com"


def test_normalize_override_at_projection_time():
    config = OutputConfig(fields=[FieldConfig(path="phone", from_="phones[0]", normalize="E164")],
                           include_confidence=False)
    result = project(_sample_profile(), config)
    assert result["phone"] == "+919876543210"


def test_on_missing_omit():
    config = OutputConfig(fields=[FieldConfig(path="headline", from_="headline")],
                           include_confidence=False, on_missing="omit")
    result = project(_sample_profile(), config)
    assert "headline" not in result


def test_on_missing_null_default():
    config = OutputConfig(fields=[FieldConfig(path="headline", from_="headline")],
                           include_confidence=False, on_missing="null")
    result = project(_sample_profile(), config)
    assert result["headline"] is None


def test_on_missing_error_raises():
    config = OutputConfig(fields=[FieldConfig(path="headline", from_="headline", required=True)],
                           include_confidence=False, on_missing="error")
    try:
        project(_sample_profile(), config)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_include_confidence_toggle():
    config = OutputConfig(fields=[FieldConfig(path="full_name", from_="full_name")], include_confidence=True)
    result = project(_sample_profile(), config)
    assert "overall_confidence" in result and "provenance" in result
