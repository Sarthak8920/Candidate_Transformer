"""
Per-field normalizers. Each returns (normalized_value, success, note).
On failure, normalized_value is None -- we never invent a guess.
"""
from __future__ import annotations
from typing import Optional, Tuple
import re
from dateutil import parser as dateparser
import phonenumbers

# ---- Skill canonicalization -------------------------------------------------

SKILL_ALIASES = {
    "js": "JavaScript", "javascript": "JavaScript", "node": "Node.js", "nodejs": "Node.js",
    "node.js": "Node.js", "py": "Python", "python": "Python", "py3": "Python",
    "react": "React", "reactjs": "React", "react.js": "React",
    "k8s": "Kubernetes", "kubernetes": "Kubernetes", "docker": "Docker",
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "psql": "PostgreSQL",
    "java": "Java", "spring": "Spring Boot", "springboot": "Spring Boot", "spring boot": "Spring Boot",
    "aws": "AWS", "golang": "Go", "go": "Go", "c++": "C++", "cpp": "C++",
    "ml": "Machine Learning", "machine learning": "Machine Learning",
    "tensorflow": "TensorFlow", "pytorch": "PyTorch", "sql": "SQL", "redis": "Redis",
    "typescript": "TypeScript", "ts": "TypeScript", "html": "HTML", "css": "CSS",
    "vault": "HashiCorp Vault", "hashicorp vault": "HashiCorp Vault",
}

COUNTRY_NAME_TO_ISO = {
    "united states": "US", "usa": "US", "u.s.a.": "US", "us": "US",
    "india": "IN", "united kingdom": "GB", "uk": "GB", "germany": "DE",
    "canada": "CA", "france": "FR", "australia": "AU", "singapore": "SG",
}


def normalize_skill(raw: str) -> Tuple[Optional[str], bool, Optional[str]]:
    if not raw or not raw.strip():
        return None, False, "empty skill"
    key = raw.strip().lower()
    if key in SKILL_ALIASES:
        return SKILL_ALIASES[key], True, None
    # Not in taxonomy -- pass through verbatim (title-cased) rather than dropping real signal.
    return raw.strip(), True, "unmapped: not in canonical skill taxonomy"


_VAGUE_DATE_WORDS = {"summer", "winter", "spring", "fall", "autumn", "early", "mid", "late", "q1", "q2", "q3", "q4"}


def normalize_date(raw: str) -> Tuple[Optional[str], bool, Optional[str]]:
    """Normalize a date-ish string to YYYY-MM. Returns (value, success, note)."""
    if not raw or not str(raw).strip():
        return None, False, "empty date"
    raw = str(raw).strip()
    if raw.lower() in {"present", "current", "now", "ongoing"}:
        return None, True, "current/ongoing (no end date)"
    if any(word in raw.lower() for word in _VAGUE_DATE_WORDS):
        # "Summer 2021" etc. -- never let the parser invent a specific month for a vague period.
        return None, False, f"vague/ambiguous date, not guessing a month: '{raw}'"
    try:
        dt = dateparser.parse(raw, default=None, fuzzy=True)
        if dt is None:
            return None, False, f"unparseable date: '{raw}'"
        return f"{dt.year:04d}-{dt.month:02d}", True, None
    except (ValueError, OverflowError):
        return None, False, f"unparseable date: '{raw}'"


def normalize_phone(raw: str, default_region: Optional[str] = None) -> Tuple[Optional[str], bool, Optional[str]]:
    """Normalize a phone number to E.164. default_region used when no country code present."""
    if not raw or not str(raw).strip():
        return None, False, "empty phone"
    raw = str(raw).strip()
    region_guesses = [default_region] if default_region else []
    region_guesses += ["US", "IN", "GB", None]
    for region in region_guesses:
        try:
            parsed = phonenumbers.parse(raw, region)
            if phonenumbers.is_valid_number(parsed):
                return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164), True, None
        except phonenumbers.NumberParseException:
            continue
    return None, False, f"could not normalize phone to E.164: '{raw}'"


def normalize_location(city: Optional[str], region: Optional[str], country: Optional[str]) -> Tuple[dict, bool, Optional[str]]:
    note = None
    iso = None
    if country:
        key = country.strip().lower()
        if len(country.strip()) == 2:
            iso = country.strip().upper()
        elif key in COUNTRY_NAME_TO_ISO:
            iso = COUNTRY_NAME_TO_ISO[key]
        else:
            note = f"unrecognized country '{country}', left null"
    result = {"city": city or None, "region": region or None, "country": iso}
    success = iso is not None or country is None
    return result, success, note


def normalize_email(raw: str) -> Tuple[Optional[str], bool, Optional[str]]:
    if not raw or not str(raw).strip():
        return None, False, "empty email"
    raw = raw.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", raw):
        return None, False, f"malformed email: '{raw}'"
    return raw, True, None
