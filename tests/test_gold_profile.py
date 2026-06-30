"""
Gold-profile test: given a fixed, hand-checked set of inputs for ONE
candidate, assert the merged profile matches an exact expected shape.
This is stricter than the other merge tests -- it pins down exact values,
not just "did it merge" -- and deliberately includes an edge case (a vague
date that must NOT be guessed) so a regression there fails loudly.
"""
from cdt.models import RawFieldRecord
from cdt.merge import merge_records

# ---- Fixed input, mirroring a real multi-source scenario -------------------

GOLD_INPUT_RECORDS = [
    # Structured: recruiter CSV (highest trust)
    RawFieldRecord(candidate_key="jordan.lee@example.com", field="full_name",
                    raw_value="Jordan Lee", source="csv:recruiters.csv",
                    method="direct", source_trust=0.9),
    RawFieldRecord(candidate_key="jordan.lee@example.com", field="emails",
                    raw_value="Jordan.Lee@Example.com",  # mixed case on purpose -- must normalize to lowercase
                    source="csv:recruiters.csv", method="direct", source_trust=0.9),
    RawFieldRecord(candidate_key="jordan.lee@example.com", field="phones",
                    raw_value="9876500000", source="csv:recruiters.csv",
                    method="direct", source_trust=0.9),
    RawFieldRecord(candidate_key="jordan.lee@example.com", field="experience",
                    raw_value={"company": "Initech", "title": "Backend Engineer",
                               "start": None, "end": None, "summary": None},
                    source="csv:recruiters.csv", method="direct", source_trust=0.9),

    # Structured: ATS JSON (slightly lower trust, has a real start date + a vague end date)
    RawFieldRecord(candidate_key="jordan.lee@example.com", field="experience",
                    raw_value={"company": "Initech", "title": "Senior Backend Engineer",
                               "start": "July 2020", "end": "Summer 2023", "summary": "Led payments squad"},
                    source="ats-json:ats_export.json", method="direct", source_trust=0.85),

    # Unstructured: recruiter notes (lowest trust, contributes a skill + a lower-trust headline)
    RawFieldRecord(candidate_key="jordan.lee@example.com", field="skills",
                    raw_value="Python", source="notes:n1.txt", method="nlp-extract", source_trust=0.35),
    RawFieldRecord(candidate_key="jordan.lee@example.com", field="headline",
                    raw_value="Backend engineer, payments focus", source="notes:n1.txt",
                    method="regex-extract", source_trust=0.35),
]


def test_gold_profile_jordan_lee():
    profiles = merge_records(GOLD_INPUT_RECORDS, default_region="IN")
    assert len(profiles) == 1
    p = profiles[0]

    # --- exact expected values ---
    assert p.full_name == "Jordan Lee"
    assert p.emails == ["jordan.lee@example.com"]          # lowercased
    assert p.phones == ["+919876500000"]                    # E.164, region-defaulted
    assert p.headline == "Backend engineer, payments focus"  # only source for this field, low trust but no conflict

    # experience: both CSV and ATS entries kept (different titles -> de-dupe key includes title)
    titles = {e.title for e in p.experience}
    assert titles == {"Backend Engineer", "Senior Backend Engineer"}

    # the ATS entry's real start date normalizes correctly...
    ats_entry = next(e for e in p.experience if e.title == "Senior Backend Engineer")
    assert ats_entry.start == "2020-07"

    # ...but its vague end date ("Summer 2023") must NOT be guessed -- stays null.
    assert ats_entry.end is None

    # skills: union, canonicalized
    assert any(s.name == "Python" for s in p.skills)

    # years_experience derived from earliest known start (2020) -- sanity bound, not exact
    # (exact value depends on "today", so just check it's a positive, plausible figure)
    assert p.years_experience is not None and p.years_experience >= 0

    # provenance must explain the vague-date decision, not just silently drop it
    notes = [prov.note for prov in p.provenance if prov.note]
    assert any("vague" in n.lower() for n in notes), \
        "expected a provenance note explaining why the vague end date was not guessed"
