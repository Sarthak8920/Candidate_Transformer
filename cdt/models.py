"""
Canonical candidate schema (default output shape).
This is the internal "source of truth" record shape -- always full,
always validated. The runtime config / projection layer (cdt/project.py)
reshapes this into whatever the caller asked for; it never mutates this
model directly.
"""
from __future__ import annotations
from typing import List, Optional, Literal
from pydantic import BaseModel, Field


class Provenance(BaseModel):
    field: str                 # dotted path of the canonical field this provenance entry describes
    source: str                # e.g. "csv:recruiters.csv", "github:octocat", "notes:note_003.txt"
    method: str                # e.g. "direct", "regex-extract", "api-fetch", "fuzzy-merge"
    value: Optional[str] = None      # raw/contributing value as a string (for audit trail)
    confidence: float = 0.0          # 0..1, this source's confidence in this contribution
    note: Optional[str] = None       # free-text explanation, e.g. "date unparseable, kept null"


class Location(BaseModel):
    city: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None    # ISO 3166-1 alpha-2


class Links(BaseModel):
    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None
    other: List[str] = Field(default_factory=list)


class Skill(BaseModel):
    name: str                         # canonical skill name
    confidence: float = 0.0
    sources: List[str] = Field(default_factory=list)


class ExperienceEntry(BaseModel):
    company: Optional[str] = None
    title: Optional[str] = None
    start: Optional[str] = None       # YYYY-MM
    end: Optional[str] = None         # YYYY-MM, or None if current
    summary: Optional[str] = None


class EducationEntry(BaseModel):
    institution: Optional[str] = None
    degree: Optional[str] = None
    field: Optional[str] = None
    end_year: Optional[int] = None


class CandidateProfile(BaseModel):
    """The default canonical output schema, exactly as specified in the assignment."""
    candidate_id: str
    full_name: Optional[str] = None
    emails: List[str] = Field(default_factory=list)
    phones: List[str] = Field(default_factory=list)
    location: Location = Field(default_factory=Location)
    links: Links = Field(default_factory=Links)
    headline: Optional[str] = None
    years_experience: Optional[float] = None
    skills: List[Skill] = Field(default_factory=list)
    experience: List[ExperienceEntry] = Field(default_factory=list)
    education: List[EducationEntry] = Field(default_factory=list)
    provenance: List[Provenance] = Field(default_factory=list)
    overall_confidence: float = 0.0


class RawFieldRecord(BaseModel):
    """
    Intermediate representation produced by every extractor, before merge.
    One candidate from one source produces a list of these -- one per
    canonical field it has an opinion about.
    """
    candidate_key: str          # identity key used for merging (e.g. normalized email)
    field: str                  # dotted canonical field path, e.g. "phones", "experience"
    raw_value: object           # extractor's raw value, normalize() will clean this up
    source: str                 # source identifier, e.g. "csv:recruiters.csv"
    method: Literal["direct", "regex-extract", "api-fetch", "nlp-extract", "fuzzy-merge"] = "direct"
    source_trust: float = 0.5   # static trust weight for this source type, used in conflict resolution
