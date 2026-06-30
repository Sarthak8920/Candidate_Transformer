"""
Structured source: recruiter CSV export.
Expected columns (case-insensitive, order-independent): name, email, phone,
current_company, title. Missing columns/rows are tolerated -- a garbage
row degrades to fewer fields, never a crash.
"""
from __future__ import annotations
import csv
from typing import List
from cdt.models import RawFieldRecord

SOURCE_TRUST = 0.9  # structured, operator-curated -> high trust


def extract_csv(path: str) -> List[RawFieldRecord]:
    records: List[RawFieldRecord] = []
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
                email = row.get("email", "")
                key = email.lower() if email else f"csv-noemail:{row.get('name','?')}-{row.get('phone','')}"
                source = f"csv:{path.split('/')[-1]}"

                if row.get("name"):
                    records.append(RawFieldRecord(candidate_key=key, field="full_name", raw_value=row["name"],
                                                   source=source, method="direct", source_trust=SOURCE_TRUST))
                if email:
                    records.append(RawFieldRecord(candidate_key=key, field="emails", raw_value=email,
                                                   source=source, method="direct", source_trust=SOURCE_TRUST))
                if row.get("phone"):
                    records.append(RawFieldRecord(candidate_key=key, field="phones", raw_value=row["phone"],
                                                   source=source, method="direct", source_trust=SOURCE_TRUST))
                if row.get("current_company") or row.get("title"):
                    records.append(RawFieldRecord(
                        candidate_key=key, field="experience",
                        raw_value={"company": row.get("current_company"), "title": row.get("title"),
                                   "start": None, "end": None, "summary": None},
                        source=source, method="direct", source_trust=SOURCE_TRUST))
    except (FileNotFoundError, csv.Error) as e:
        # Robust: a missing/garbage source must not crash the run.
        print(f"[warn] could not read CSV source '{path}': {e}")
    return records
