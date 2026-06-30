"""
Thin CLI surface. Example:

    python -m cdt.cli \
        --csv sample_data/recruiters.csv \
        --ats-json sample_data/ats_export.json \
        --github octocat \
        --notes sample_data/recruiter_notes/note_001.txt \
        --notes sample_data/recruiter_notes/note_002.txt \
        --config configs/custom_config.json \
        --out output.json
"""
from __future__ import annotations
import argparse
import json
import sys
from cdt.pipeline import run_pipeline, SourceSpec
from cdt.project import load_config, default_config


def main():
    parser = argparse.ArgumentParser(description="Multi-Source Candidate Data Transformer")
    parser.add_argument("--csv", action="append", default=[], help="Recruiter CSV export path(s)")
    parser.add_argument("--ats-json", action="append", default=[], help="ATS JSON blob path(s)")
    parser.add_argument("--github", action="append", default=[], help="GitHub profile URL(s) or username(s)")
    parser.add_argument("--notes", action="append", default=[], help="Recruiter notes .txt path(s)")
    parser.add_argument("--resume", action="append", default=[], help="Resume PDF/DOCX path(s)")
    parser.add_argument("--config", default=None, help="Path to a custom output config JSON; omit for default schema")
    parser.add_argument("--github-cache-dir", default="sample_data/github_cache",
                         help="Cache dir for GitHub API responses (keeps reruns deterministic)")
    parser.add_argument("--default-region", default=None, help="Fallback region (e.g. 'US') for phone normalization")
    parser.add_argument("--out", default=None, help="Output file path; prints to stdout if omitted")
    args = parser.parse_args()

    sources = []
    sources += [SourceSpec("csv", p) for p in args.csv]
    sources += [SourceSpec("ats_json", p) for p in args.ats_json]
    sources += [SourceSpec("github", p) for p in args.github]
    sources += [SourceSpec("notes", p) for p in args.notes]
    sources += [SourceSpec("resume", p) for p in args.resume]

    if not sources:
        print("No sources provided. Use --csv/--ats-json/--github/--notes (at least one structured, one unstructured).",
              file=sys.stderr)
        sys.exit(1)

    config = load_config(args.config) if args.config else default_config()
    results = run_pipeline(sources, config=config, default_region=args.default_region,
                            github_cache_dir=args.github_cache_dir)

    output = json.dumps(results, indent=2, default=str)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"Wrote {len(results)} candidate(s) to {args.out}")
    else:
        print(output)


if __name__ == "__main__":
    main()
