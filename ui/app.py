"""
UI for the Multi-Source Candidate Data Transformer.

Thin by design (per the assignment's stated priority -- the engine matters
far more than UI polish), but laid out for clarity: a guided sidebar, a
one-click sample-data demo, summary metrics, and per-candidate cards with
confidence indicators instead of a raw JSON wall. Every result still calls
the exact same cdt.pipeline.run_pipeline() the CLI uses.

Run with:  streamlit run ui/app.py
"""
import json
import sys
import os
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
from cdt.pipeline import run_pipeline, SourceSpec
from cdt.project import load_config, default_config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE_DIR = os.path.join(ROOT, "sample_data")
GITHUB_CACHE_DIR = os.path.join(SAMPLE_DIR, "github_cache")

st.set_page_config(page_title="Candidate Data Transformer", page_icon="🧩", layout="wide")

st.markdown("""
<style>
.block-container { padding-top: 2rem; }
.metric-card { background: #f7f8fa; border-radius: 10px; padding: 1rem; border: 1px solid #e6e6e9; }
.source-pill {
  display:inline-block; padding:2px 10px; border-radius:999px; font-size:0.75rem;
  background:#eef2ff; color:#3b3fae; margin:2px 4px 2px 0;
}
.confidence-high { color: #1a7f37; font-weight: 600; }
.confidence-mid { color: #9a6700; font-weight: 600; }
.confidence-low { color: #cf222e; font-weight: 600; }
</style>
""", unsafe_allow_html=True)

st.title("🧩 Multi-Source Candidate Data Transformer")
st.caption("One canonical profile per candidate, merged across sources, with provenance and confidence on every field.")

if "results" not in st.session_state:
    st.session_state.results = None
if "ran_config_label" not in st.session_state:
    st.session_state.ran_config_label = None


def confidence_class(score):
    if score is None:
        return "confidence-low"
    if score >= 0.7:
        return "confidence-high"
    if score >= 0.4:
        return "confidence-mid"
    return "confidence-low"


def load_sample_sources():
    return {
        "csv": [os.path.join(SAMPLE_DIR, "recruiters.csv")],
        "ats_json": [os.path.join(SAMPLE_DIR, "ats_export.json")],
        "notes": [os.path.join(SAMPLE_DIR, "recruiter_notes", "note_001.txt"),
                  os.path.join(SAMPLE_DIR, "recruiter_notes", "note_002.txt")],
        "resume": [os.path.join(SAMPLE_DIR, "resume_mina_tran.pdf")],
        "github": ["arjunmehta-dev"],
    }


# ---------------------------------------------------------------- Sidebar ---
with st.sidebar:
    st.header("Run the pipeline")

    use_sample = st.toggle("Use built-in sample data", value=True,
                            help="One-click demo using the repo's sample_data/ files. Turn off to upload your own.")

    sources_for_run = {"csv": [], "ats_json": [], "notes": [], "resume": [], "github": []}
    tmp_paths_to_cleanup = []

    if use_sample:
        sources_for_run = load_sample_sources()
        st.success("Loaded: recruiters.csv, ats_export.json, 2 notes, 1 resume, GitHub: arjunmehta-dev")
    else:
        with st.expander("📄 Structured sources", expanded=True):
            csv_files = st.file_uploader("Recruiter CSV export(s)", type=["csv"], accept_multiple_files=True)
            ats_files = st.file_uploader("ATS JSON blob(s)", type=["json"], accept_multiple_files=True)
        with st.expander("🧩 Unstructured sources", expanded=True):
            notes_files = st.file_uploader("Recruiter notes (.txt)", type=["txt"], accept_multiple_files=True)
            resume_files = st.file_uploader("Resume(s) (.pdf/.docx)", type=["pdf", "docx"], accept_multiple_files=True)
            github_usernames_raw = st.text_input("GitHub username(s), comma-separated", value="")

    st.divider()
    st.subheader("Output shape")
    config_mode = st.radio("Schema", ["Default schema", "Upload custom config"], horizontal=False)
    custom_config_file = None
    if config_mode == "Upload custom config":
        custom_config_file = st.file_uploader("Custom config JSON", type=["json"])
        st.caption("No file? Try `configs/custom_config.json` from the repo.")

    default_region = st.text_input("Default phone region (e.g. IN, US)", value="IN" if use_sample else "")

    run_clicked = st.button("▶ Run pipeline", type="primary", width="stretch")

# ------------------------------------------------------------- Run logic ---
if run_clicked:
    with tempfile.TemporaryDirectory() as tmpdir:
        specs = []

        if use_sample:
            for p in sources_for_run["csv"]:
                specs.append(SourceSpec("csv", p))
            for p in sources_for_run["ats_json"]:
                specs.append(SourceSpec("ats_json", p))
            for p in sources_for_run["notes"]:
                specs.append(SourceSpec("notes", p))
            for p in sources_for_run["resume"]:
                specs.append(SourceSpec("resume", p))
            for username in sources_for_run["github"]:
                specs.append(SourceSpec("github", username))
        else:
            for f in csv_files or []:
                path = os.path.join(tmpdir, f.name)
                open(path, "wb").write(f.getvalue())
                specs.append(SourceSpec("csv", path))
            for f in ats_files or []:
                path = os.path.join(tmpdir, f.name)
                open(path, "wb").write(f.getvalue())
                specs.append(SourceSpec("ats_json", path))
            for f in notes_files or []:
                path = os.path.join(tmpdir, f.name)
                open(path, "wb").write(f.getvalue())
                specs.append(SourceSpec("notes", path))
            for f in resume_files or []:
                path = os.path.join(tmpdir, f.name)
                open(path, "wb").write(f.getvalue())
                specs.append(SourceSpec("resume", path))
            for username in [u.strip() for u in github_usernames_raw.split(",") if u.strip()]:
                specs.append(SourceSpec("github", username))

        if not specs:
            st.warning("Add at least one structured source (CSV/ATS JSON) and one unstructured source "
                       "(notes/resume/GitHub) in the sidebar — or turn on sample data.")
        else:
            if config_mode == "Upload custom config" and custom_config_file is not None:
                cfg_path = os.path.join(tmpdir, "config.json")
                open(cfg_path, "wb").write(custom_config_file.getvalue())
                config = load_config(cfg_path)
                config_label = "Custom config"
            else:
                config = default_config()
                config_label = "Default schema"

            with st.spinner("Extracting → normalizing → merging → projecting → validating..."):
                results = run_pipeline(specs, config=config, default_region=default_region or None,
                                        github_cache_dir=GITHUB_CACHE_DIR)

            st.session_state.results = results
            st.session_state.ran_config_label = config_label

# ------------------------------------------------------------ Results UI ---
results = st.session_state.results

if results is None:
    st.info("👈 Configure sources on the left (or just toggle on sample data) and click **Run pipeline**.")
else:
    st.success(f"**{st.session_state.ran_config_label}** · {len(results)} candidate profile(s) produced")

    n = len(results)
    confidences = [c.get("overall_confidence") for c in results if c.get("overall_confidence") is not None]
    avg_conf = round(sum(confidences) / len(confidences), 2) if confidences else None
    all_sources = sorted({p["source"].split(":")[0] for c in results for p in (c.get("provenance") or [])})

    col1, col2, col3 = st.columns(3)
    col1.metric("Candidates", n)
    col2.metric("Avg. confidence", avg_conf if avg_conf is not None else "—")
    col3.metric("Source types merged", len(all_sources))

    st.divider()

    search = st.text_input("🔍 Filter by name", value="")
    filtered = [c for c in results if not search or search.lower() in (c.get("full_name") or "").lower()]

    for c in filtered:
        name = c.get("full_name") or "(no name extracted)"
        conf = c.get("overall_confidence")
        conf_label = f"{conf:.2f}" if isinstance(conf, (int, float)) else "—"
        cls = confidence_class(conf)

        with st.container(border=True):
            top_l, top_r = st.columns([4, 1])
            with top_l:
                st.subheader(name)
                emails = c.get("emails") or []
                phones = c.get("phones") or []
                if emails:
                    st.caption(f"✉️ {', '.join(emails)}")
                if phones:
                    st.caption(f"📞 {', '.join(phones)}")
            with top_r:
                st.markdown(f"<span class='{cls}'>Confidence: {conf_label}</span>", unsafe_allow_html=True)

            sources_seen = sorted({p["source"].split(":")[0] for p in (c.get("provenance") or [])})
            if sources_seen:
                pills = "".join(f"<span class='source-pill'>{s}</span>" for s in sources_seen)
                st.markdown(pills, unsafe_allow_html=True)

            skills = c.get("skills")
            if skills:
                if isinstance(skills[0], dict):
                    skill_names = [s.get("name") for s in skills if s.get("name")]
                else:
                    skill_names = [s for s in skills if s]
                if skill_names:
                    st.write("**Skills:** " + ", ".join(skill_names))

            tab_profile, tab_provenance, tab_raw = st.tabs(["Profile", "Provenance", "Raw JSON"])
            with tab_profile:
                shown = {k: v for k, v in c.items() if k != "provenance"}
                st.json(shown)
            with tab_provenance:
                prov = c.get("provenance")
                if prov:
                    st.dataframe(prov, width="stretch", hide_index=True)
                else:
                    st.caption("Provenance not included in this output config.")
            with tab_raw:
                st.code(json.dumps(c, indent=2, default=str), language="json")

    st.divider()
    combined = json.dumps(results, indent=2, default=str)
    st.download_button("⬇ Download full JSON output", data=combined,
                        file_name="candidate_output.json", mime="application/json",
                        width="stretch")
