# Multi-Source Candidate Data Transformer

Eightfold Engineering Intern (Jul–Dec 2026) Assignment — Stage 2 implementation.

Turns messy candidate data from multiple sources into one canonical, deduplicated,
provenance-tracked profile per candidate — and reshapes that output at runtime via
a config, with no code changes.

See `Sarthak Kumar_sharthakkumar003@gmail.com_Eightfold.pdf` (in this repo) for the
Stage 1 design document this implementation follows.

## Sources implemented

- **Structured:** Recruiter CSV export (`cdt/extractors/csv_extractor.py`), ATS JSON blob with deliberately mismatched field names (`cdt/extractors/ats_json_extractor.py`)
- **Unstructured:** GitHub public profile via REST API (`cdt/extractors/github_extractor.py`), recruiter notes free text (`cdt/extractors/notes_extractor.py`), resume PDF/DOCX (`cdt/extractors/resume_extractor.py`)

That's 2 structured + 3 unstructured — covers both required groups with margin.

## Pipeline

```
ingest → extract → normalize → merge & resolve conflicts → score confidence
       → project (runtime config) → validate → emit JSON
```

- **Extract** (`cdt/extractors/`): each source maps its native fields onto a list of `RawFieldRecord`s.
- **Normalize** (`cdt/normalize.py`): dates → `YYYY-MM`, phones → E.164, skills → canonical taxonomy, location → `{city, region, ISO-3166-1 alpha-2 country}`. Anything that doesn't normalize cleanly becomes `null` with a provenance note — never a guess.
- **Merge & resolve** (`cdt/merge.py`): groups records by candidate identity (email → phone → fuzzy name+company fallback, flagged when fuzzy) and resolves field-level conflicts by source-trust ranking (multi-valued fields are unioned, not picked).
- **Project** (`cdt/project.py`): applies the runtime `OutputConfig` (field subset, rename via `from`, per-field `normalize` override, `include_confidence` toggle, `on_missing` policy) against the canonical record — the canonical record itself is never mutated.
- **Validate** (`cdt/validate.py`): checks the *projected* shape against what the config actually asked for; a failing record degrades per `on_missing` rather than crashing the batch.

## Setup

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

## Running it

Default schema, all five source types:

```bash
PYTHONPATH=. python3 -m cdt.cli \
  --csv sample_data/recruiters.csv \
  --ats-json sample_data/ats_export.json \
  --notes sample_data/recruiter_notes/note_001.txt \
  --notes sample_data/recruiter_notes/note_002.txt \
  --resume sample_data/resume_mina_tran.pdf \
  --github arjunmehta-dev \
  --github-cache-dir sample_data/github_cache \
  --default-region IN \
  --out sample_data/sample_output_default.json
```

Custom config (subset + rename + normalize override, matching the assignment's example config):

```bash
PYTHONPATH=. python3 -m cdt.cli \
  --csv sample_data/recruiters.csv \
  --ats-json sample_data/ats_export.json \
  --notes sample_data/recruiter_notes/note_001.txt \
  --notes sample_data/recruiter_notes/note_002.txt \
  --resume sample_data/resume_mina_tran.pdf \
  --github arjunmehta-dev \
  --github-cache-dir sample_data/github_cache \
  --config configs/custom_config.json \
  --default-region IN \
  --out sample_data/sample_output_custom.json
```

Committed outputs from both of these runs already live in `sample_data/sample_output_default.json`
and `sample_data/sample_output_custom.json`.

### CLI flags

| Flag | Meaning |
|---|---|
| `--csv` | Recruiter CSV export path (repeatable) |
| `--ats-json` | ATS JSON blob path (repeatable) |
| `--github` | GitHub username or profile URL (repeatable) |
| `--notes` | Recruiter notes `.txt` path (repeatable) |
| `--resume` | Resume PDF or DOCX path (repeatable) |
| `--config` | Path to a custom `OutputConfig` JSON; omit for the default schema |
| `--github-cache-dir` | Where GitHub API responses are cached, for deterministic reruns |
| `--default-region` | Fallback region (e.g. `IN`) for phone numbers with no country code |
| `--out` | Output file path; prints to stdout if omitted |

## Minimal UI (optional)

A Streamlit UI is included at `ui/app.py` for demoing the pipeline visually —
it calls the exact same `run_pipeline()` function the CLI uses, so there's no
separate logic to keep in sync. Per the assignment, the CLI alone is sufficient;
this is just easier to walk a non-technical audience through on a screen.

```bash
streamlit run ui/app.py
```

It opens with a **"Use built-in sample data"** toggle on by default — leave it on
and click **Run pipeline** to immediately see all five source types merged, no
manual uploading needed. Turn the toggle off to upload your own CSV/ATS JSON/notes/
resume files and type in real GitHub usernames instead.

Results show as: a summary row (candidate count, average confidence, source types
merged), then one card per candidate with name/email/phone, color-coded confidence,
a "source pill" per contributing source, and three tabs — **Profile** (clean view),
**Provenance** (a sortable table of every value's source/method/confidence), and
**Raw JSON**. A search box filters candidates by name. Switch "Default schema" to
"Upload custom config" in the sidebar (try `configs/custom_config.json`) and re-run
to see the same data reshaped without touching any code.

## Tests

```bash
PYTHONPATH=. python3 -m pytest tests/ -v
```

28 tests covering normalizers, merge/conflict-resolution (including the fuzzy-match
edge case and its false-positive counterpart -- two different people sharing a name
must NOT merge), an exact gold-profile comparison, the resume extractor, and the
projection/config engine.

## Notes on the GitHub source & determinism

GitHub's public REST API is rate-limited per IP without auth. To keep runs
**deterministic** (a stated constraint), the extractor checks `--github-cache-dir`
first and only calls the live API on a cache miss, writing the response for next
time. `sample_data/github_cache/arjunmehta-dev.json` is a committed fixture so the
sample run above works offline/rate-limit-free out of the box. Point `--github` at
any real username with an empty cache dir to see the live-fetch path.

## Edge cases handled (see design doc for the full list)

- Missing/garbage source file → caught per-source, run continues with what's left.
- Same person, no shared email across sources → falls back to fuzzy name+company
  match, flagged `low_confidence_merge` in provenance for audit.
- Vague/ambiguous dates ("Summer 2021") → kept `null` rather than letting the date
  parser guess a specific month (this was actually caught by a failing unit test
  during development — see `tests/test_normalize.py`).
- Garbage phone numbers / unparseable years → degrade to `null` with a provenance
  note, never invented.
- Skill not in the canonical taxonomy → passed through verbatim with an `unmapped`
  note rather than silently dropped.

## What's deliberately descoped

LinkedIn scraping (auth/ToS risk, low reliability-to-effort ratio), resume OCR for
scanned/image-only PDFs (text-extractable PDFs/DOCX only — see `cdt/extractors/resume_extractor.py`),
real-time incremental updates (this is a batch pipeline), and a full UI beyond the
thin Streamlit wrapper in `ui/app.py`.

## Project layout

```
cdt/
  models.py        canonical schema (CandidateProfile, RawFieldRecord, etc.)
  normalize.py      per-field normalizers
  extractors/       one module per source type
  merge.py          identity matching + conflict resolution
  project.py        runtime config + projection engine
  validate.py       projected-output validation
  pipeline.py       orchestrates the whole run
  cli.py            CLI entry point
ui/
  app.py            minimal Streamlit UI (optional, wraps the same pipeline)
sample_data/        sample inputs + committed sample outputs + GitHub cache
configs/            example custom output config
tests/              pytest suite
```
