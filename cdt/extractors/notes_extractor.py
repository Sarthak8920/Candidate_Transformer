"""
Unstructured source: recruiter notes (.txt free text). No guaranteed
structure at all -- we use conservative regexes/keyword spotting rather
than guessing, and anything we can't confidently extract is simply left
out rather than invented.

This is intentionally simple regex/keyword extraction rather than a full
NLP pipeline -- defensible under time pressure, and false negatives here
are far safer than false positives for a system whose stated failure mode
is "wrong-but-confident is worse than honestly-empty".
"""
from __future__ import annotations
import re
from typing import List
from cdt.models import RawFieldRecord
from cdt.normalize import SKILL_ALIASES

SOURCE_TRUST = 0.35  # free text, lowest structural confidence

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(\+?\d[\d\-\s()]{8,}\d)")


def extract_notes(path: str) -> List[RawFieldRecord]:
    records: List[RawFieldRecord] = []
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError as e:
        print(f"[warn] could not read notes file '{path}': {e}")
        return []

    source = f"notes:{path.split('/')[-1]}"
    email_match = EMAIL_RE.search(text)
    key = email_match.group(0).lower() if email_match else f"notes-noemail:{path.split('/')[-1]}"

    if email_match:
        records.append(RawFieldRecord(candidate_key=key, field="emails", raw_value=email_match.group(0),
                                       source=source, method="regex-extract", source_trust=SOURCE_TRUST))

    phone_match = PHONE_RE.search(text)
    if phone_match:
        records.append(RawFieldRecord(candidate_key=key, field="phones", raw_value=phone_match.group(0).strip(),
                                       source=source, method="regex-extract", source_trust=SOURCE_TRUST))

    # Keyword-spot known skills in free text (case-insensitive whole-word match).
    lowered = text.lower()
    for alias, canonical in SKILL_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", lowered):
            records.append(RawFieldRecord(candidate_key=key, field="skills", raw_value=canonical,
                                           source=source, method="nlp-extract", source_trust=SOURCE_TRUST))

    # "Name: ..." or "Candidate: ..." line, if present -- conservative, no free-floating name guessing.
    name_match = re.search(r"(?:Name|Candidate)\s*:\s*(.+)", text, re.IGNORECASE)
    if name_match:
        records.append(RawFieldRecord(candidate_key=key, field="full_name", raw_value=name_match.group(1).strip(),
                                       source=source, method="regex-extract", source_trust=SOURCE_TRUST))
    return records
