"""
Validates a *projected* output dict against the field list the caller's
config requested -- so validation always matches the requested shape,
not the full canonical schema. Degrades a record (per on_missing) rather
than crashing the batch on failure.
"""
from __future__ import annotations
from typing import List, Tuple
from cdt.project import OutputConfig


def validate_projected(record: dict, config: OutputConfig) -> Tuple[bool, List[str]]:
    errors: List[str] = []
    for fc in config.fields:
        if fc.path not in record:
            if fc.required and config.on_missing != "omit":
                errors.append(f"missing required field '{fc.path}'")
            continue
        if fc.required and record[fc.path] is None and config.on_missing == "error":
            errors.append(f"required field '{fc.path}' is null")
    return (len(errors) == 0), errors
