"""
Runtime config: reshapes the canonical CandidateProfile into whatever
output shape the caller asks for -- WITHOUT touching the canonical record
or the engine code. This is the "configurable output" twist.
"""
from __future__ import annotations
from typing import List, Optional, Literal, Any
from pydantic import BaseModel, Field as PydanticField, ConfigDict
import json

from cdt.models import CandidateProfile
from cdt.normalize import normalize_phone, normalize_skill, normalize_date


class FieldConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    path: str                                  # output key, e.g. "primary_email"
    from_: Optional[str] = PydanticField(default=None, alias="from")  # canonical source path, e.g. "emails[0]"
    type: str = "string"
    required: bool = False
    normalize: Optional[str] = None            # "E164" | "canonical" | "YYYY-MM" | None


class OutputConfig(BaseModel):
    fields: List[FieldConfig]
    include_confidence: bool = True
    on_missing: Literal["null", "omit", "error"] = "null"


def load_config(path: str) -> OutputConfig:
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    fields = [FieldConfig(path=fc["path"], from_=fc.get("from", fc["path"]), type=fc.get("type", "string"),
                           required=fc.get("required", False), normalize=fc.get("normalize"))
              for fc in raw["fields"]]
    return OutputConfig(fields=fields, include_confidence=raw.get("include_confidence", True),
                         on_missing=raw.get("on_missing", "null"))


def default_config() -> OutputConfig:
    """The default schema, expressed as a config -- so default and custom output
    share exactly the same projection code path (no special-casing)."""
    field_paths = ["candidate_id", "full_name", "emails", "phones", "location", "links", "headline",
                   "years_experience", "skills", "experience", "education"]
    return OutputConfig(
        fields=[FieldConfig(path=p, from_=p) for p in field_paths],
        include_confidence=True, on_missing="null",
    )


def _resolve_path(profile_dict: dict, path: str) -> Any:
    """Resolves a dotted/indexed path against the canonical profile dict.
    Supports: 'field', 'field.sub', 'field[idx]', and 'field[].sub' (maps
    sub over every item in a list field). Returns None if not resolvable."""
    if "[]." in path:
        base, sub = path.split("[].", 1)
        items = profile_dict.get(base)
        if not isinstance(items, list):
            return None
        out = []
        for item in items:
            cur = item
            for segment in sub.split("."):
                cur = cur.get(segment) if isinstance(cur, dict) else getattr(cur, segment, None)
            out.append(cur)
        return out
    if path.endswith("[]"):
        return profile_dict.get(path[:-2])

    cur: Any = profile_dict
    parts = path.replace("]", "").split("[")
    field_name = parts[0]
    idx = int(parts[1]) if len(parts) > 1 else None
    for segment in field_name.split("."):
        if cur is None:
            return None
        cur = cur.get(segment) if isinstance(cur, dict) else getattr(cur, segment, None)
    if idx is not None:
        if isinstance(cur, list) and len(cur) > idx:
            return cur[idx]
        return None
    return cur


def _apply_normalize(value: Any, kind: Optional[str]) -> Any:
    if value is None or not kind:
        return value
    if kind.upper() == "E164":
        norm, ok, _ = normalize_phone(str(value))
        return norm if ok else value
    if kind == "canonical":
        if isinstance(value, list):
            out = []
            for v in value:
                norm, ok, _ = normalize_skill(str(v))
                out.append(norm if ok else v)
            return out
        norm, ok, _ = normalize_skill(str(value))
        return norm if ok else value
    if kind == "YYYY-MM":
        norm, ok, _ = normalize_date(str(value))
        return norm if ok else value
    return value


def project(profile: CandidateProfile, config: OutputConfig) -> dict:
    """Projects a canonical CandidateProfile into the shape described by config.
    Never mutates `profile`; returns a brand-new dict."""
    profile_dict = profile.model_dump()
    out: dict = {}

    for fc in config.fields:
        value = _resolve_path(profile_dict, fc.from_ or fc.path)
        value = _apply_normalize(value, fc.normalize)

        if value is None:
            if fc.required and config.on_missing == "error":
                raise ValueError(f"Required field '{fc.path}' is missing and on_missing='error'")
            if config.on_missing == "omit":
                continue
            out[fc.path] = None
        else:
            out[fc.path] = value

    if config.include_confidence:
        out["overall_confidence"] = profile_dict.get("overall_confidence")
        out["provenance"] = profile_dict.get("provenance")

    return out
