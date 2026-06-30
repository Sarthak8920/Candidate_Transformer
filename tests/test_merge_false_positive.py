"""
Negative test for the merge engine: two DIFFERENT people who happen to share
a first+last name must stay separate when nothing else (email, phone,
employer) overlaps. This is the inverse of the fuzzy-merge test -- proving
the fallback identity match doesn't over-trigger on name similarity alone.
"""
from cdt.models import RawFieldRecord
from cdt.merge import merge_records


def test_same_name_different_person_does_not_merge():
    records = [
        # Candidate A: Priya Sharma, backend engineer at Initech
        RawFieldRecord(candidate_key="priya.sharma@example.com", field="full_name",
                        raw_value="Priya Sharma", source="csv:recruiters.csv",
                        method="direct", source_trust=0.9),
        RawFieldRecord(candidate_key="priya.sharma@example.com", field="emails",
                        raw_value="priya.sharma@example.com", source="csv:recruiters.csv",
                        method="direct", source_trust=0.9),
        RawFieldRecord(candidate_key="priya.sharma@example.com", field="experience",
                        raw_value={"company": "Initech", "title": "Backend Engineer",
                                   "start": None, "end": None, "summary": None},
                        source="csv:recruiters.csv", method="direct", source_trust=0.9),

        # Candidate B: a different Priya Sharma, UX researcher at Umbrella Designs --
        # same name, no shared email/phone, no shared employer.
        RawFieldRecord(candidate_key="priya.sharma.design@example.com", field="full_name",
                        raw_value="Priya Sharma", source="csv:recruiters_namesake.csv",
                        method="direct", source_trust=0.9),
        RawFieldRecord(candidate_key="priya.sharma.design@example.com", field="emails",
                        raw_value="priya.sharma.design@example.com", source="csv:recruiters_namesake.csv",
                        method="direct", source_trust=0.9),
        RawFieldRecord(candidate_key="priya.sharma.design@example.com", field="experience",
                        raw_value={"company": "Umbrella Designs", "title": "UX Researcher",
                                   "start": None, "end": None, "summary": None},
                        source="csv:recruiters_namesake.csv", method="direct", source_trust=0.9),
    ]

    profiles = merge_records(records)

    # Both have distinct emails, so they're both email-keyed groups already --
    # the fuzzy-merge fallback only ever folds *placeholder* (no-email) groups
    # into an email-keyed one, so two distinct emails should never collapse.
    assert len(profiles) == 2
    all_companies = [e.company for p in profiles for e in p.experience]
    assert "Initech" in all_companies
    assert "Umbrella Designs" in all_companies
    # crucially: each profile should have exactly one company, not both merged together
    for p in profiles:
        assert len(p.experience) == 1


def test_same_name_no_email_different_employer_does_not_fuzzy_merge():
    """The riskier case: NEITHER record has an email, same name, but employers
    differ -- the fuzzy match's employer-overlap signal must keep them apart."""
    records = [
        RawFieldRecord(candidate_key="notes-noemail:n1.txt", field="full_name",
                        raw_value="Priya Sharma", source="notes:n1.txt",
                        method="regex-extract", source_trust=0.35),
        RawFieldRecord(candidate_key="notes-noemail:n1.txt", field="experience",
                        raw_value={"company": "Initech", "title": None,
                                   "start": None, "end": None, "summary": None},
                        source="notes:n1.txt", method="regex-extract", source_trust=0.35),

        RawFieldRecord(candidate_key="notes-noemail:n2.txt", field="full_name",
                        raw_value="Priya Sharma", source="notes:n2.txt",
                        method="regex-extract", source_trust=0.35),
        RawFieldRecord(candidate_key="notes-noemail:n2.txt", field="experience",
                        raw_value={"company": "Umbrella Designs", "title": None,
                                   "start": None, "end": None, "summary": None},
                        source="notes:n2.txt", method="regex-extract", source_trust=0.35),
    ]

    profiles = merge_records(records)

    # Two no-email groups never get fuzzy-compared against each other in the
    # current implementation (only placeholder -> email-keyed comparisons happen),
    # so this should naturally stay as 2 separate (low-confidence) candidates.
    assert len(profiles) == 2
