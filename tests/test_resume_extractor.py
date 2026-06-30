"""Tests for the resume PDF/DOCX extractor."""
import pytest
from cdt.extractors.resume_extractor import extract_resume

pdfplumber = pytest.importorskip("pdfplumber")


def test_resume_extracts_core_fields():
    records = extract_resume("sample_data/resume_mina_tran.pdf")
    by_field = {}
    for r in records:
        by_field.setdefault(r.field, []).append(r.raw_value)

    assert by_field.get("emails") == ["mina.tran@example.com"]
    assert by_field.get("full_name") == ["Mina Tran"]
    assert "links.github" in by_field
    assert "links.linkedin" in by_field
    assert "React" in by_field.get("skills", [])
    assert "SQL" in by_field.get("skills", [])


def test_resume_unsupported_extension_returns_empty_not_crash():
    records = extract_resume("sample_data/resume_mina_tran.txt")
    assert records == []


def test_resume_missing_file_returns_empty_not_crash():
    records = extract_resume("sample_data/does_not_exist.pdf")
    assert records == []
