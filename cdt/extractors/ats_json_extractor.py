"""
Structured source: ATS JSON export. Field names deliberately do NOT match
our canonical names (that's the point of this source per the assignment) --
this module is the explicit mapping layer.
"""
from __future__ import annotations
import json
from typing import List
from cdt.models import RawFieldRecord

SOURCE_TRUST = 0.85  # structured, but third-party ATS data -> slightly below recruiter CSV


def _map_one(entry: dict, source: str) -> List[RawFieldRecord]:
    records: List[RawFieldRecord] = []
    # ATS native field names, intentionally mismatched: "candidate_name", "contact_email",
    # "mobile", "employer", "job_title", "edu_history", "work_history"
    email = (entry.get("contact_email") or "").strip()
    key = email.lower() if email else f"ats-noemail:{entry.get('candidate_name','?')}"

    if entry.get("candidate_name"):
        records.append(RawFieldRecord(candidate_key=key, field="full_name", raw_value=entry["candidate_name"],
                                       source=source, method="direct", source_trust=SOURCE_TRUST))
    if email:
        records.append(RawFieldRecord(candidate_key=key, field="emails", raw_value=email,
                                       source=source, method="direct", source_trust=SOURCE_TRUST))
    if entry.get("mobile"):
        records.append(RawFieldRecord(candidate_key=key, field="phones", raw_value=entry["mobile"],
                                       source=source, method="direct", source_trust=SOURCE_TRUST))
    if entry.get("employer") or entry.get("job_title"):
        records.append(RawFieldRecord(
            candidate_key=key, field="experience",
            raw_value={"company": entry.get("employer"), "title": entry.get("job_title"),
                       "start": entry.get("start_date"), "end": entry.get("end_date"), "summary": None},
            source=source, method="direct", source_trust=SOURCE_TRUST))
    for edu in entry.get("edu_history", []) or []:
        records.append(RawFieldRecord(
            candidate_key=key, field="education",
            raw_value={"institution": edu.get("school"), "degree": edu.get("degree_name"),
                       "field": edu.get("major"), "end_year": edu.get("grad_year")},
            source=source, method="direct", source_trust=SOURCE_TRUST))
    for wh in entry.get("work_history", []) or []:
        records.append(RawFieldRecord(
            candidate_key=key, field="experience",
            raw_value={"company": wh.get("employer"), "title": wh.get("job_title"),
                       "start": wh.get("start_date"), "end": wh.get("end_date"), "summary": wh.get("notes")},
            source=source, method="direct", source_trust=SOURCE_TRUST))
    loc = entry.get("location_str")
    if loc:
        records.append(RawFieldRecord(candidate_key=key, field="location_raw", raw_value=loc,
                                       source=source, method="direct", source_trust=SOURCE_TRUST))
    return records


def extract_ats_json(path: str) -> List[RawFieldRecord]:
    records: List[RawFieldRecord] = []
    source = f"ats-json:{path.split('/')[-1]}"
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        entries = data if isinstance(data, list) else data.get("candidates", [])
        for entry in entries:
            try:
                records.extend(_map_one(entry, source))
            except (AttributeError, TypeError) as e:
                print(f"[warn] skipping malformed ATS entry: {e}")
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"[warn] could not read ATS JSON source '{path}': {e}")
    return records
