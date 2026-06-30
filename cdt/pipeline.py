"""
Pipeline orchestrator: ingest -> extract -> merge/resolve -> project -> validate -> emit.
Each source is wrapped in its own try/except so one bad source degrades
gracefully instead of crashing the whole run (the "Robust" constraint).
"""
from __future__ import annotations
from typing import List, Optional
from cdt.models import RawFieldRecord
from cdt.extractors.csv_extractor import extract_csv
from cdt.extractors.ats_json_extractor import extract_ats_json
from cdt.extractors.github_extractor import extract_github
from cdt.extractors.notes_extractor import extract_notes
from cdt.extractors.resume_extractor import extract_resume
from cdt.extractors.resume_extractor import extract_resume
from cdt.merge import merge_records
from cdt.project import OutputConfig, default_config, project
from cdt.validate import validate_projected


class SourceSpec:
    def __init__(self, kind: str, path: str):
        self.kind = kind   # "csv" | "ats_json" | "github" | "notes" | "resume"
        self.path = path


def run_pipeline(sources: List[SourceSpec], config: Optional[OutputConfig] = None,
                  default_region: Optional[str] = None, github_cache_dir: Optional[str] = None) -> List[dict]:
    config = config or default_config()
    all_records: List[RawFieldRecord] = []

    for src in sources:
        try:
            if src.kind == "csv":
                all_records.extend(extract_csv(src.path))
            elif src.kind == "ats_json":
                all_records.extend(extract_ats_json(src.path))
            elif src.kind == "github":
                all_records.extend(extract_github(src.path, cache_dir=github_cache_dir))
            elif src.kind == "notes":
                all_records.extend(extract_notes(src.path))
            elif src.kind == "resume":
                all_records.extend(extract_resume(src.path))
            elif src.kind == "resume":
                all_records.extend(extract_resume(src.path))
            else:
                print(f"[warn] unknown source kind '{src.kind}', skipping")
        except Exception as e:  # noqa: BLE001 -- deliberately broad: one bad source must never kill the run
            print(f"[warn] source '{src.path}' ({src.kind}) failed entirely, skipping: {e}")

    profiles = merge_records(all_records, default_region=default_region)

    results: List[dict] = []
    for profile in profiles:
        projected = project(profile, config)
        ok, errors = validate_projected(projected, config)
        if not ok:
            print(f"[warn] candidate {profile.candidate_id} failed validation: {errors}")
            # Degrade gracefully: null out fields the validator flagged rather than dropping the record.
            for fc in config.fields:
                if fc.required and projected.get(fc.path) is None and config.on_missing == "null":
                    projected[fc.path] = None
        results.append(projected)
    return results
