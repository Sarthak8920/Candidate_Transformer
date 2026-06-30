"""
Unstructured source: resume file (PDF or DOCX). Like recruiter notes, this
is free text with no guaranteed structure, so extraction is conservative:
regex/keyword-spotting for contact info and skills, and a best-effort scan
for an "Experience"/"Education" section using common header words. Anything
not confidently extractable is left out rather than guessed -- a resume's
layout varies too much to safely infer company/title/dates without real
NLP, and a wrong guess here is worse than an honest gap.

Text-extractable PDFs/DOCX only -- scanned/image-only PDFs are explicitly
descoped (see design doc); they'd need OCR, which is a separate effort.
"""
from __future__ import annotations
import re
from typing import List, Optional
from cdt.models import RawFieldRecord
from cdt.normalize import SKILL_ALIASES

SOURCE_TRUST = 0.5  # unstructured, but candidate-authored (vs. recruiter-authored notes) -> a bit more trust than notes

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(\+?\d[\d\-\s()]{8,}\d)")
LINKEDIN_RE = re.compile(r"(https?://)?(www\.)?linkedin\.com/in/[A-Za-z0-9_-]+", re.IGNORECASE)
GITHUB_RE = re.compile(r"(https?://)?(www\.)?github\.com/[A-Za-z0-9_-]+", re.IGNORECASE)
SECTION_HEADER_RE = re.compile(
    r"^\s*(experience|work experience|employment|education|skills|summary|profile|projects)\s*:?\s*$",
    re.IGNORECASE | re.MULTILINE,
)


def _read_pdf_text(path: str) -> str:
    import pdfplumber
    text_parts = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    return "\n".join(text_parts)


def _read_docx_text(path: str) -> str:
    import docx
    document = docx.Document(path)
    return "\n".join(p.text for p in document.paragraphs)


def _split_sections(text: str) -> dict:
    """Best-effort split into named sections using common header lines.
    Anything before the first recognized header goes under 'header' (name/contact area)."""
    matches = list(SECTION_HEADER_RE.finditer(text))
    sections = {}
    if not matches:
        sections["header"] = text
        return sections
    sections["header"] = text[: matches[0].start()]
    for i, m in enumerate(matches):
        name = m.group(1).lower()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sections[name] = text[start:end].strip()
    return sections


def _guess_name(header_text: str) -> Optional[str]:
    """Conservative heuristic: the first non-empty line that isn't an email/phone/URL
    and looks like a plausible name (2-4 title-cased words, no digits)."""
    for line in header_text.splitlines():
        line = line.strip()
        if not line or EMAIL_RE.search(line) or PHONE_RE.search(line) or "http" in line.lower():
            continue
        words = line.split()
        if 1 < len(words) <= 4 and all(w[:1].isupper() for w in words if w) and not any(c.isdigit() for c in line):
            return line
        break  # only ever consider the very first content line -- don't keep guessing further down
    return None


def extract_resume(path: str) -> List[RawFieldRecord]:
    records: List[RawFieldRecord] = []
    try:
        if path.lower().endswith(".pdf"):
            text = _read_pdf_text(path)
        elif path.lower().endswith(".docx"):
            text = _read_docx_text(path)
        else:
            print(f"[warn] unsupported resume file type for '{path}', skipping")
            return []
    except Exception as e:  # noqa: BLE001 -- a corrupt/unreadable resume must not crash the run
        print(f"[warn] could not read resume '{path}': {e}")
        return []

    if not text or not text.strip():
        print(f"[warn] resume '{path}' produced no extractable text (likely scanned/image-only, descoped) -- skipping")
        return []

    source = f"resume:{path.split('/')[-1]}"
    sections = _split_sections(text)
    header_text = sections.get("header", "")

    email_match = EMAIL_RE.search(text)
    key = email_match.group(0).lower() if email_match else f"resume-noemail:{path.split('/')[-1]}"

    if email_match:
        records.append(RawFieldRecord(candidate_key=key, field="emails", raw_value=email_match.group(0),
                                       source=source, method="regex-extract", source_trust=SOURCE_TRUST))

    phone_match = PHONE_RE.search(header_text) or PHONE_RE.search(text)
    if phone_match:
        records.append(RawFieldRecord(candidate_key=key, field="phones", raw_value=phone_match.group(0).strip(),
                                       source=source, method="regex-extract", source_trust=SOURCE_TRUST))

    name = _guess_name(header_text)
    if name:
        records.append(RawFieldRecord(candidate_key=key, field="full_name", raw_value=name,
                                       source=source, method="regex-extract", source_trust=SOURCE_TRUST * 0.8))

    linkedin_match = LINKEDIN_RE.search(text)
    if linkedin_match:
        url = linkedin_match.group(0)
        url = url if url.startswith("http") else f"https://{url}"
        records.append(RawFieldRecord(candidate_key=key, field="links.linkedin", raw_value=url,
                                       source=source, method="regex-extract", source_trust=SOURCE_TRUST))

    github_match = GITHUB_RE.search(text)
    if github_match:
        url = github_match.group(0)
        url = url if url.startswith("http") else f"https://{url}"
        records.append(RawFieldRecord(candidate_key=key, field="links.github", raw_value=url,
                                       source=source, method="regex-extract", source_trust=SOURCE_TRUST))

    # Skills: keyword-spot known aliases anywhere in the doc (same conservative approach as notes).
    lowered = text.lower()
    for alias, canonical in SKILL_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", lowered):
            records.append(RawFieldRecord(candidate_key=key, field="skills", raw_value=canonical,
                                           source=source, method="nlp-extract", source_trust=SOURCE_TRUST))

    # Experience/education: we deliberately do NOT try to parse structured company/title/dates
    # out of free-text resume sections -- layouts vary too much to do this reliably without
    # real NLP, and a wrong guess here is worse than an honest gap. Instead, surface the raw
    # section text as a low-confidence summary so a human reviewer isn't left with nothing.
    raw_exp_text = sections.get("experience") or sections.get("work experience") or sections.get("employment")
    if raw_exp_text:
        records.append(RawFieldRecord(
            candidate_key=key, field="experience",
            raw_value={"company": None, "title": None, "start": None, "end": None,
                       "summary": raw_exp_text.strip()[:500]},
            source=source, method="nlp-extract", source_trust=SOURCE_TRUST * 0.5))

    if sections.get("education"):
        records.append(RawFieldRecord(
            candidate_key=key, field="education",
            raw_value={"institution": None, "degree": None, "field": None, "end_year": None},
            source=source, method="nlp-extract", source_trust=SOURCE_TRUST * 0.3))

    return records
