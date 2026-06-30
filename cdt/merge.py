"""
Merge engine: groups RawFieldRecords into candidates and resolves conflicts.

Identity matching (§3 of design doc):
  1. exact match on normalized email
  2. fallback: exact match on normalized phone
  3. fallback: fuzzy match on (full_name + any shared experience.company), gated
     by a similarity threshold -- flagged as a low-confidence merge in provenance.

Conflict resolution per field:
  - multi-valued fields (emails, phones, skills, experience, education): union + de-dupe
  - scalar fields (full_name, headline, location, years_experience): highest
    (source_trust * normalization_success) wins; losers are recorded in provenance,
    never silently discarded.
"""
from __future__ import annotations
from collections import defaultdict
from difflib import SequenceMatcher
from typing import Dict, List, Tuple
import uuid

from cdt.models import RawFieldRecord, CandidateProfile, Provenance, Skill, ExperienceEntry, EducationEntry, Location, Links
from cdt.normalize import normalize_date, normalize_phone, normalize_skill, normalize_location, normalize_email

MULTI_VALUED_FIELDS = {"emails", "phones", "skills", "experience", "education", "links.other"}
FUZZY_NAME_THRESHOLD = 0.86


def _similar(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()


def group_by_identity(records: List[RawFieldRecord]) -> Dict[str, List[RawFieldRecord]]:
    """Groups raw records by candidate_key, with a fuzzy-match fallback pass
    for keys that look like 'no email available' placeholders."""
    groups: Dict[str, List[RawFieldRecord]] = defaultdict(list)
    for r in records:
        groups[r.candidate_key].append(r)

    # Fuzzy-merge pass: try to fold "no-email" placeholder groups into a real
    # email-keyed group if names + a shared employer match closely enough.
    email_keyed = {k: v for k, v in groups.items() if "@" in k}
    placeholder_keyed = {k: v for k, v in groups.items() if "@" not in k}

    merged: Dict[str, List[RawFieldRecord]] = {k: list(v) for k, v in email_keyed.items()}
    leftover: Dict[str, List[RawFieldRecord]] = {}

    def _names(recs):
        return [r.raw_value for r in recs if r.field == "full_name" and isinstance(r.raw_value, str)]

    def _companies(recs):
        out = []
        for r in recs:
            if r.field == "experience" and isinstance(r.raw_value, dict) and r.raw_value.get("company"):
                out.append(r.raw_value["company"])
        return out

    for pkey, precs in placeholder_keyed.items():
        p_names = _names(precs)
        p_companies = set(_companies(precs))
        best_key, best_score = None, 0.0
        for ekey, erecs in merged.items():
            e_names = _names(erecs)
            e_companies = set(_companies(erecs))
            name_score = max((_similar(pn, en) for pn in p_names for en in e_names), default=0.0)
            company_overlap = bool(p_companies & e_companies)
            score = name_score + (0.1 if company_overlap else 0.0)
            if score > best_score:
                best_score, best_key = score, ekey
        if best_key and best_score >= FUZZY_NAME_THRESHOLD:
            for r in precs:
                merged[best_key].append(RawFieldRecord(
                    candidate_key=best_key, field=r.field, raw_value=r.raw_value,
                    source=r.source, method=r.method, source_trust=r.source_trust * 0.85,  # discount for uncertain merge
                ))
            merged[best_key].append(RawFieldRecord(
                candidate_key=best_key, field="_provenance_note", raw_value="low_confidence_merge",
                source=precs[0].source, method="fuzzy-merge", source_trust=best_score,
            ))
        else:
            leftover[pkey] = precs

    merged.update(leftover)
    return merged


def _best_scalar(records: List[RawFieldRecord]) -> Tuple[object, List[RawFieldRecord]]:
    """Pick the highest-trust successfully-resolved value; return (winner_value, all_records_for_provenance)."""
    ranked = sorted(records, key=lambda r: -r.source_trust)
    return (ranked[0].raw_value if ranked else None), ranked


def build_candidate(key: str, records: List[RawFieldRecord], default_region: str = None) -> CandidateProfile:
    by_field: Dict[str, List[RawFieldRecord]] = defaultdict(list)
    for r in records:
        by_field[r.field].append(r)

    profile = CandidateProfile(candidate_id=str(uuid.uuid5(uuid.NAMESPACE_DNS, key)))
    provenance: List[Provenance] = []
    field_confidences: List[float] = []

    if by_field.get("_provenance_note"):
        for r in by_field["_provenance_note"]:
            provenance.append(Provenance(field="_merge", source=r.source, method=r.method,
                                          value=str(r.raw_value), confidence=r.source_trust,
                                          note="identity resolved via fuzzy name+company match"))

    # full_name (scalar)
    if by_field.get("full_name"):
        winner, ranked = _best_scalar(by_field["full_name"])
        profile.full_name = winner
        for r in ranked:
            provenance.append(Provenance(field="full_name", source=r.source, method=r.method,
                                          value=str(r.raw_value), confidence=r.source_trust))
        field_confidences.append(ranked[0].source_trust)

    # emails (multi)
    emails = []
    for r in by_field.get("emails", []):
        norm, ok, note = normalize_email(r.raw_value)
        provenance.append(Provenance(field="emails", source=r.source, method=r.method,
                                      value=str(r.raw_value), confidence=r.source_trust if ok else 0.0, note=note))
        if ok and norm not in emails:
            emails.append(norm)
    profile.emails = emails
    if by_field.get("emails"):
        field_confidences.append(max((r.source_trust for r in by_field["emails"]), default=0.0))

    # phones (multi)
    phones = []
    for r in by_field.get("phones", []):
        norm, ok, note = normalize_phone(r.raw_value, default_region=default_region)
        provenance.append(Provenance(field="phones", source=r.source, method=r.method,
                                      value=str(r.raw_value), confidence=r.source_trust if ok else 0.0, note=note))
        if ok and norm not in phones:
            phones.append(norm)
    profile.phones = phones
    if by_field.get("phones"):
        field_confidences.append(max((r.source_trust if normalize_phone(r.raw_value, default_region)[1] else 0.0
                                       for r in by_field["phones"]), default=0.0))

    # headline (scalar)
    if by_field.get("headline"):
        winner, ranked = _best_scalar(by_field["headline"])
        profile.headline = winner
        for r in ranked:
            provenance.append(Provenance(field="headline", source=r.source, method=r.method,
                                          value=str(r.raw_value), confidence=r.source_trust))
        field_confidences.append(ranked[0].source_trust)

    # location: gather raw + structured
    loc_candidates = list(by_field.get("location_raw", []))
    if loc_candidates:
        winner, ranked = _best_scalar(loc_candidates)
        parts = [p.strip() for p in str(winner).split(",") if p.strip()]
        city = parts[0] if len(parts) >= 1 else None
        region = parts[1] if len(parts) >= 3 else None
        country = parts[-1] if len(parts) >= 2 else (parts[0] if len(parts) == 1 else None)
        if len(parts) == 1:
            city = None  # a single bare token is most likely just a country/region, not a city
        norm, ok, note = normalize_location(city, region, country)
        profile.location = Location(**norm)
        for r in ranked:
            provenance.append(Provenance(field="location", source=r.source, method=r.method,
                                          value=str(r.raw_value), confidence=r.source_trust if ok else 0.3, note=note))
        field_confidences.append(ranked[0].source_trust if ok else 0.3)

    # links.github / links.linkedin
    if by_field.get("links.github"):
        winner, ranked = _best_scalar(by_field["links.github"])
        profile.links.github = winner
        for r in ranked:
            provenance.append(Provenance(field="links.github", source=r.source, method=r.method,
                                          value=str(r.raw_value), confidence=r.source_trust))

    if by_field.get("links.linkedin"):
        winner, ranked = _best_scalar(by_field["links.linkedin"])
        profile.links.linkedin = winner
        for r in ranked:
            provenance.append(Provenance(field="links.linkedin", source=r.source, method=r.method,
                                          value=str(r.raw_value), confidence=r.source_trust))

    # links.linkedin
    if by_field.get("links.linkedin"):
        winner, ranked = _best_scalar(by_field["links.linkedin"])
        profile.links.linkedin = winner
        for r in ranked:
            provenance.append(Provenance(field="links.linkedin", source=r.source, method=r.method,
                                          value=str(r.raw_value), confidence=r.source_trust))

    # skills (multi, union + canonicalize, aggregate confidence/sources per skill)
    skill_map: Dict[str, Skill] = {}
    for r in by_field.get("skills", []):
        norm, ok, note = normalize_skill(str(r.raw_value))
        provenance.append(Provenance(field="skills", source=r.source, method=r.method,
                                      value=str(r.raw_value), confidence=r.source_trust if ok else 0.0, note=note))
        if not ok:
            continue
        if norm not in skill_map:
            skill_map[norm] = Skill(name=norm, confidence=r.source_trust, sources=[r.source])
        else:
            existing = skill_map[norm]
            existing.confidence = min(1.0, existing.confidence + 0.15 * r.source_trust)  # cross-source agreement boost
            if r.source not in existing.sources:
                existing.sources.append(r.source)
    profile.skills = list(skill_map.values())
    if profile.skills:
        field_confidences.append(sum(s.confidence for s in profile.skills) / len(profile.skills))

    # experience (multi -- union, de-dupe by company+title+start)
    seen_exp = set()
    experience: List[ExperienceEntry] = []
    for r in by_field.get("experience", []):
        raw = r.raw_value if isinstance(r.raw_value, dict) else {}
        start_norm, s_ok, s_note = normalize_date(raw.get("start")) if raw.get("start") else (None, True, None)
        end_norm, e_ok, e_note = normalize_date(raw.get("end")) if raw.get("end") else (None, True, None)
        sig = (raw.get("company"), raw.get("title"), start_norm)
        provenance.append(Provenance(field="experience", source=r.source, method=r.method,
                                      value=str(raw), confidence=r.source_trust, note=s_note or e_note))
        if sig in seen_exp:
            continue
        seen_exp.add(sig)
        experience.append(ExperienceEntry(company=raw.get("company"), title=raw.get("title"),
                                           start=start_norm, end=end_norm, summary=raw.get("summary")))
    profile.experience = experience
    if by_field.get("experience"):
        field_confidences.append(max(r.source_trust for r in by_field["experience"]))

    # education (multi -- union, de-dupe by institution+degree)
    seen_edu = set()
    education: List[EducationEntry] = []
    for r in by_field.get("education", []):
        raw = r.raw_value if isinstance(r.raw_value, dict) else {}
        sig = (raw.get("institution"), raw.get("degree"))
        provenance.append(Provenance(field="education", source=r.source, method=r.method,
                                      value=str(raw), confidence=r.source_trust))
        if sig in seen_edu:
            continue
        seen_edu.add(sig)
        end_year_raw = raw.get("end_year")
        try:
            end_year = int(end_year_raw) if end_year_raw is not None else None
        except (ValueError, TypeError):
            end_year = None
            provenance.append(Provenance(field="education", source=r.source, method=r.method,
                                          value=str(end_year_raw), confidence=0.0,
                                          note=f"unparseable end_year '{end_year_raw}', kept null"))
        education.append(EducationEntry(institution=raw.get("institution"), degree=raw.get("degree"),
                                         field=raw.get("field"), end_year=end_year))
    profile.education = education
    if by_field.get("education"):
        field_confidences.append(max(r.source_trust for r in by_field["education"]))

    # years_experience: derive from earliest experience.start to now if not given directly
    if profile.experience:
        starts = [e.start for e in profile.experience if e.start]
        if starts:
            earliest_year = min(int(s.split("-")[0]) for s in starts)
            from datetime import date
            profile.years_experience = max(0, date.today().year - earliest_year)

    profile.provenance = provenance
    profile.overall_confidence = round(sum(field_confidences) / len(field_confidences), 3) if field_confidences else 0.0
    return profile


def merge_records(records: List[RawFieldRecord], default_region: str = None) -> List[CandidateProfile]:
    groups = group_by_identity(records)
    return [build_candidate(key, recs, default_region=default_region) for key, recs in groups.items()]
