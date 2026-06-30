"""
Unstructured source: GitHub profile. Uses the public REST API (no auth
required for public data, rate-limited). Because hitting a live API breaks
strict determinism, this extractor accepts an optional `cache_dir`: if a
cached JSON response exists for a username it's reused, otherwise we fetch
live and write the cache. This keeps repeated runs deterministic while
still demonstrating real API integration.

Identity note: GitHub has no email guarantee, so candidate_key falls back
to "github:<username>" when no public email is present -- merge.py's
fuzzy-match step is what reconciles this with other sources.
"""
from __future__ import annotations
import json
import os
import re
from typing import List, Optional
import requests
from cdt.models import RawFieldRecord

SOURCE_TRUST = 0.55  # unstructured/self-reported profile data -> moderate trust
API_BASE = "https://api.github.com"


def _username_from_url(url_or_username: str) -> str:
    m = re.search(r"github\.com/([A-Za-z0-9-]+)", url_or_username)
    return m.group(1) if m else url_or_username.strip().lstrip("@")


def _load_or_fetch(username: str, cache_dir: Optional[str]) -> Optional[dict]:
    cache_path = os.path.join(cache_dir, f"{username}.json") if cache_dir else None
    if cache_path and os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            return json.load(f)
    try:
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "candidate-data-transformer/1.0"}
        resp = requests.get(f"{API_BASE}/users/{username}", timeout=8, headers=headers)
        if resp.status_code != 200:
            print(f"[warn] GitHub API returned {resp.status_code} for '{username}'")
            return None
        profile = resp.json()
        repos_resp = requests.get(f"{API_BASE}/users/{username}/repos", timeout=8,
                                   params={"per_page": 100, "sort": "updated"}, headers=headers)
        profile["_repos"] = repos_resp.json() if repos_resp.status_code == 200 else []
        if cache_path:
            os.makedirs(cache_dir, exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(profile, f)
        return profile
    except requests.RequestException as e:
        print(f"[warn] GitHub fetch failed for '{username}': {e}")
        return None


def extract_github(url_or_username: str, cache_dir: Optional[str] = None) -> List[RawFieldRecord]:
    username = _username_from_url(url_or_username)
    profile = _load_or_fetch(username, cache_dir)
    if not profile:
        return []

    source = f"github:{username}"
    key = (profile.get("email") or f"github:{username}").lower()
    records: List[RawFieldRecord] = []

    if profile.get("name"):
        records.append(RawFieldRecord(candidate_key=key, field="full_name", raw_value=profile["name"],
                                       source=source, method="api-fetch", source_trust=SOURCE_TRUST))
    if profile.get("email"):
        records.append(RawFieldRecord(candidate_key=key, field="emails", raw_value=profile["email"],
                                       source=source, method="api-fetch", source_trust=SOURCE_TRUST))
    if profile.get("bio"):
        records.append(RawFieldRecord(candidate_key=key, field="headline", raw_value=profile["bio"],
                                       source=source, method="api-fetch", source_trust=SOURCE_TRUST))
    if profile.get("html_url"):
        records.append(RawFieldRecord(candidate_key=key, field="links.github", raw_value=profile["html_url"],
                                       source=source, method="api-fetch", source_trust=SOURCE_TRUST))
    if profile.get("location"):
        records.append(RawFieldRecord(candidate_key=key, field="location_raw", raw_value=profile["location"],
                                       source=source, method="api-fetch", source_trust=SOURCE_TRUST))

    # Languages used across repos -> skill signal
    langs = {}
    for repo in profile.get("_repos", []) or []:
        lang = repo.get("language")
        if lang:
            langs[lang] = langs.get(lang, 0) + 1
    for lang, count in sorted(langs.items(), key=lambda kv: -kv[1]):
        records.append(RawFieldRecord(candidate_key=key, field="skills", raw_value=lang,
                                       source=source, method="api-fetch", source_trust=min(0.4 + 0.05 * count, 0.7)))
    return records
