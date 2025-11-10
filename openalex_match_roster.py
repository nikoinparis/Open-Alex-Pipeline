#!/usr/bin/env python3
"""
OpenAlex Author Matcher (UCB via affiliations + last_known_institutions)
=======================================================================

What it does
------------
1) Reads a roster CSV in the current folder.
   - Prefers a file with 'Faculty List' in its name; otherwise first *.csv.
   - Needs a 'Name' column; if missing, tries to create from given/family name columns.

2) For each name, queries OpenAlex Authors:
   - Uses server-side filter for UC Berkeley (by ROR) to keep results tight.
   - Requests BOTH:
       * affiliations[].institution (past/current with years)
       * last_known_institutions[]  (plural, current known institutions)
   - Accepts a candidate iff UC Berkeley appears in either place.

3) Writes:
   - ./output/openalex_matches.csv
       columns: faculty_name, openalex_id, display_name, works_count, ucb_affiliation
   - ./output/openalex_not_found.csv
       columns: faculty_name, notes
   - ./cache/openalex_candidates.jsonl  (raw candidates for auditing)

Run
---
    python openalex_match_roster.py

IMPORTANT
---------
- Set CONTACT_EMAIL to a real address you control (OpenAlex requires it).
- Your environment may warn about LibreSSL; that's okay. The script still works.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd
import requests

# ------------- YOU MUST SET THIS -------------
CONTACT_EMAIL = "nikot@berkeley.edu"   # <-- put a real email you control
# ---------------------------------------------

# Constants & config
BASE_AUTHORS = "https://api.openalex.org/authors"
# UC Berkeley ROR
UCB_ROR_URL = "https://ror.org/01an7q238"
UCB_ROR_ID  = "01an7q238"
UCB_NAME_LOWER = "university of california, berkeley"

UA = {"User-Agent": f"Haas-FT-UCB-Matcher/3.1 (mailto:{CONTACT_EMAIL})"}

OUTPUT_DIR = Path("./output")
CACHE_DIR  = Path("./cache")
CANDIDATE_LOG = CACHE_DIR / "openalex_candidates.jsonl"

RETRIES = 3
TIMEOUT = 30
SLEEP_BETWEEN_REQUESTS = 0.20
PER_PAGE = 25


# ---------- Roster helpers ----------
def find_roster_csv() -> Path:
    here = Path.cwd()
    preferred = sorted(here.glob("*(Master)*Faculty List*.csv")) + sorted(here.glob("*Faculty List*.csv"))
    if preferred:
        return preferred[0]
    csvs = sorted(here.glob("*.csv"))
    if not csvs:
        raise FileNotFoundError("No CSV file found in this folder.")
    return csvs[0]


def ensure_name_column(df: pd.DataFrame) -> Tuple[pd.DataFrame, str]:
    if "Name" in df.columns:
        return df, "Name"

    given_candidates = [
        "Author's given name", "Authors given name", "Given name",
        "First Name", "First"
    ]
    family_candidates = [
        "Author's family name", "Authors family name", "Family name",
        "Last Name", "Last"
    ]

    def pick(opts):
        for c in opts:
            if c in df.columns:
                return c
        return None

    gcol = pick(given_candidates)
    fcol = pick(family_candidates)
    if gcol and fcol:
        new = df.copy()
        new["Name"] = (
            new[gcol].fillna("").astype(str).str.strip()
            + " "
            + new[fcol].fillna("").astype(str).str.strip()
        ).str.replace(r"\s+", " ", regex=True).str.strip()
        return new, "Name"

    raise SystemExit(
        "No 'Name' column and could not build one from given/family name columns.\n"
        f"Columns found: {list(df.columns)}"
    )
# ------------------------------------


# ---------- Matching helpers ----------
def token_overlap(a: str, b: str) -> float:
    A = set(re.findall(r"[a-z]+", (a or "").lower()))
    B = set(re.findall(r"[a-z]+", (b or "").lower()))
    return (len(A & B) / len(A | B)) if A and B else 0.0


def is_ucb_institution(inst: Dict) -> bool:
    """True if institution matches UC Berkeley (by ROR or exact name)."""
    if not inst:
        return False
    ror = (inst.get("ror") or "").lower()
    if UCB_ROR_ID in ror:
        return True
    name = (inst.get("display_name") or "").lower()
    return UCB_NAME_LOWER in name


def author_has_ucb_affil(author: Dict) -> bool:
    """
    Accept if UC Berkeley appears in either:
      - affiliations[].institution
      - last_known_institutions[]  (note plural)
    """
    # past/current affiliations (with years)
    for aff in author.get("affiliations") or []:
        inst = (aff or {}).get("institution") or {}
        if is_ucb_institution(inst):
            return True

    # plural current institutions array
    for inst in author.get("last_known_institutions") or []:
        if is_ucb_institution(inst or {}):
            return True

    return False


def pick_best_by_name(target_name: str, candidates: List[Dict]) -> Optional[Dict]:
    best, best_score = None, -1.0
    for c in candidates:
        sc = token_overlap(target_name, c.get("display_name") or "")
        if sc > best_score:
            best, best_score = c, sc
    return best


def build_session() -> requests.Session:
    s = requests.Session()
    s.headers.update(UA)
    return s


def search_openalex_author(sess: requests.Session, name: str, per_page: int = PER_PAGE) -> List[Dict]:
    """
    Query OpenAlex Authors API for a name, already server-side filtered to UC Berkeley
    (by ROR) to keep results small and fast.
    """
    params = {
        "search": name,
        "per_page": per_page,
        # Nested filter on affiliations -> institution -> ror
        "filter": f"affiliations.institution.ror:{UCB_ROR_URL}",
        # Request both affiliations and last_known_institutions (plural!)
        "select": "id,display_name,works_count,affiliations,last_known_institutions",
        "mailto": CONTACT_EMAIL,
    }
    for attempt in range(RETRIES):
        try:
            r = sess.get(BASE_AUTHORS, params=params, timeout=TIMEOUT)
            if r.status_code == 200:
                return (r.json() or {}).get("results", []) or []
            time.sleep(1 + attempt)
        except requests.RequestException:
            time.sleep(1 + attempt)
    return []
# -------------------------------------


def main() -> None:
    if "YOUR_EMAIL@berkeley.edu" in CONTACT_EMAIL:
        print("⚠️  Please set CONTACT_EMAIL at the top of this file to a real address before running.")
        # Not exiting, but OpenAlex may return 403 without a proper email.

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    roster_csv = find_roster_csv()
    print(f"📄 Using roster CSV: {roster_csv.name}")

    df = pd.read_csv(roster_csv)
    df, name_col = ensure_name_column(df)
    print(f"🔎 Name column: {name_col}")

    matches_rows: List[Dict] = []
    not_found_rows: List[Dict] = []

    sess = build_session()
    with open(CANDIDATE_LOG, "w", encoding="utf-8") as logf:
        for _, row in df.iterrows():
            name = str(row[name_col]).strip()
            if not name:
                continue

            candidates = search_openalex_author(sess, name)
            # Audit log the raw candidates
            logf.write(json.dumps({"query": name, "candidates": candidates}, ensure_ascii=False) + "\n")

            if not candidates:
                not_found_rows.append({"faculty_name": name, "notes": "No UC Berkeley-affiliated candidates returned"})
                continue

            # Safety check (should already be true due to filter)
            ucb_only = [c for c in candidates if author_has_ucb_affil(c)]
            if not ucb_only:
                not_found_rows.append({"faculty_name": name, "notes": "UC Berkeley not found in fields"})
                continue

            best = pick_best_by_name(name, ucb_only)
            matches_rows.append({
                "faculty_name": name,
                "openalex_id": best.get("id"),
                "display_name": best.get("display_name"),
                "works_count": best.get("works_count", 0),
                "ucb_affiliation": True,
            })

            time.sleep(SLEEP_BETWEEN_REQUESTS)

    pd.DataFrame(matches_rows).to_csv(OUTPUT_DIR / "openalex_matches.csv", index=False)
    pd.DataFrame(not_found_rows).to_csv(OUTPUT_DIR / "openalex_not_found.csv", index=False)

    print("\n✅ Done (UCB matcher with affiliations + last_known_institutions).")
    print(f"→ Matches:    {OUTPUT_DIR / 'openalex_matches.csv'}")
    print(f"→ Not found:  {OUTPUT_DIR / 'openalex_not_found.csv'}")
    print(f"→ Candidates: {CANDIDATE_LOG}\n")


if __name__ == "__main__":
    main()