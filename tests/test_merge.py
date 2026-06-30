from cdt.models import RawFieldRecord
from cdt.merge import merge_records


def test_email_match_merges_two_sources():
    records = [
        RawFieldRecord(candidate_key="a@x.com", field="full_name", raw_value="A Person",
                        source="csv:s1", method="direct", source_trust=0.9),
        RawFieldRecord(candidate_key="a@x.com", field="emails", raw_value="a@x.com",
                        source="csv:s1", method="direct", source_trust=0.9),
        RawFieldRecord(candidate_key="a@x.com", field="emails", raw_value="a@x.com",
                        source="ats-json:s2", method="direct", source_trust=0.85),
    ]
    profiles = merge_records(records)
    assert len(profiles) == 1
    assert profiles[0].full_name == "A Person"
    assert profiles[0].emails == ["a@x.com"]


def test_fuzzy_name_company_merge_without_shared_email():
    records = [
        RawFieldRecord(candidate_key="x@y.com", field="full_name", raw_value="Jordan Lee",
                        source="csv:s1", method="direct", source_trust=0.9),
        RawFieldRecord(candidate_key="x@y.com", field="emails", raw_value="x@y.com",
                        source="csv:s1", method="direct", source_trust=0.9),
        RawFieldRecord(candidate_key="x@y.com", field="experience",
                        raw_value={"company": "Acme", "title": "Eng", "start": None, "end": None, "summary": None},
                        source="csv:s1", method="direct", source_trust=0.9),
        RawFieldRecord(candidate_key="notes-noemail:n1.txt", field="full_name", raw_value="Jordan Lee",
                        source="notes:n1.txt", method="regex-extract", source_trust=0.35),
        RawFieldRecord(candidate_key="notes-noemail:n1.txt", field="experience",
                        raw_value={"company": "Acme", "title": None, "start": None, "end": None, "summary": None},
                        source="notes:n1.txt", method="regex-extract", source_trust=0.35),
        RawFieldRecord(candidate_key="notes-noemail:n1.txt", field="skills", raw_value="Python",
                        source="notes:n1.txt", method="nlp-extract", source_trust=0.35),
    ]
    profiles = merge_records(records)
    assert len(profiles) == 1  # should fold into one candidate via fuzzy match
    assert profiles[0].full_name == "Jordan Lee"
    assert any(s.name == "Python" for s in profiles[0].skills)


def test_unrelated_candidates_stay_separate():
    records = [
        RawFieldRecord(candidate_key="a@x.com", field="full_name", raw_value="Alice",
                        source="csv:s1", method="direct", source_trust=0.9),
        RawFieldRecord(candidate_key="b@y.com", field="full_name", raw_value="Bob",
                        source="csv:s1", method="direct", source_trust=0.9),
    ]
    profiles = merge_records(records)
    assert len(profiles) == 2


def test_source_trust_wins_scalar_conflict():
    records = [
        RawFieldRecord(candidate_key="a@x.com", field="headline", raw_value="High trust headline",
                        source="csv:s1", method="direct", source_trust=0.9),
        RawFieldRecord(candidate_key="a@x.com", field="headline", raw_value="Low trust headline",
                        source="notes:n1.txt", method="regex-extract", source_trust=0.3),
    ]
    profiles = merge_records(records)
    assert profiles[0].headline == "High trust headline"
    # the losing value must still be recorded in provenance, not discarded
    assert any(p.value == "Low trust headline" for p in profiles[0].provenance)


def test_garbage_phone_does_not_crash_and_is_excluded():
    records = [
        RawFieldRecord(candidate_key="a@x.com", field="phones", raw_value="not-a-number",
                        source="csv:s1", method="direct", source_trust=0.9),
    ]
    profiles = merge_records(records)
    assert profiles[0].phones == []
