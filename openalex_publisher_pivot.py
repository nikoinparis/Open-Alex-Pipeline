#!/usr/bin/env python3
"""
openalex_publisher_pivot_v2.py
------------------------------
Builds two outputs from your roster + matches + works data:

1) ./output/ft_author_journal_matrix.csv
   Columns (EXACT order):
   - Author Family Name
   - Authors Given Name
   - Authors Full Name
   - Open Alex ID
   - The Amount of Works               <-- total # of works in the date range
   - [FT Top-50 journal columns ...]   <-- per-author counts per journal
   - [11 recommendation journal columns ...]

2) ./output/ft_journal_totals.csv
   Columns: category, journal_name, total_count
   - Includes ALL Top-50 and ALL 11 recommendation venues,
     even if total_count = 0 (explicitly listed).
   - Also includes every other observed “Other” venue with its total count.

Run:
    python openalex_publisher_pivot_v2.py

Requirements:
    pip install pandas
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Tuple, Set
import pandas as pd
from collections import Counter, defaultdict

# ───────────────────────── CONFIG ─────────────────────────
# Edit these paths to match your files
ROSTER_CSV   = Path("2022-2026 Faculty List.csv")
MATCHES_CSV  = Path("./output/openalex_matches.csv")  # produced by the matcher (faculty_name, openalex_id, display_name)
WORKS_CSV    = Path("./output/openalex_works_2022-01-01_to_2025-11-09.csv")  # set to your actual works CSV (from openalex_fetch_works.py)

OUTPUT_DIR           = Path("./output")
AUTHOR_MATRIX_CSV    = OUTPUT_DIR / "ft_author_journal_matrix.csv"
JOURNAL_TOTALS_CSV   = OUTPUT_DIR / "ft_journal_totals.csv"

# Financial Times Top-50 journals
FT50 = [
    "Academy of Management Journal",
    "Academy of Management Review",
    "Accounting, Organizations and Society",
    "Administrative Science Quarterly",
    "American Economic Review",
    "Contemporary Accounting Research",
    "Econometrica",
    "Entrepreneurship Theory and Practice",
    "Harvard Business Review",
    "Human Relations",
    "Human Resource Management",
    "Information Systems Research",
    "Journal of Accounting and Economics",
    "Journal of Accounting Research",
    "Journal of Applied Psychology",
    "Journal of Business Ethics",
    "Journal of Business Venturing",
    "Journal of Consumer Psychology",
    "Journal of Consumer Research",
    "Journal of Finance",
    "Journal of Financial and Quantitative Analysis",
    "Journal of Financial Economics",
    "Journal of International Business Studies",
    "Journal of Management",
    "Journal of Management Information Systems",
    "Journal of Management Studies",
    "Journal of Marketing",
    "Journal of Marketing Research",
    "Journal of Operations Management",
    "Journal of Political Economy",
    "Journal of the Academy of Marketing Science",
    "Management Science",
    "Manufacturing and Service Operations Management",
    "Marketing Science",
    "MIS Quarterly",
    "Operations Research",
    "Organization Science",
    "Organization Studies",
    "Organizational Behavior and Human Decision Processes",
    "Production and Operations Management",
    "Quarterly Journal of Economics",
    "Research Policy",
    "Review of Accounting Studies",
    "Review of Economic Studies",
    "Review of Finance",
    "Review of Financial Studies",
    "Sloan Management Review",
    "Strategic Entrepreneurship Journal",
    "Strategic Management Journal",
    "The Accounting Review",
]

# 11 additional recommendation venues (match on core title)
FT11 = [
    "Academy of Management Annals",
    "Academy of Management Learning and Education",
    "American Journal of Sociology",
    "American Sociological Review",
    "Annals of Statistics",
    "Annual Review of Sociology",
    "Human Resource Management Journal",
    "Journal of the Association for Information Systems",
    "Personnel Psychology",
    "Psychological Science",
    "Public Administration Review",
]

# Known alias fixes (map typical OpenAlex/host_venue names to official FT labels)
ALIASES: Dict[str, str] = {
    # FT label -> OpenAlex common title variant
    "Sloan Management Review": "MIT Sloan Management Review",
}

# Requested author-identifying columns (EXACT header spellings)
AUTHOR_OUT_COLS = [
    "Author Family Name",
    "Authors Given Name",
    "Authors Full Name",
    "Open Alex ID",
    "The Amount of Works",
]
# ──────────────────────────────────────────────────────────

NAME_SPLIT_COMMA = re.compile(r"\s*,\s*")

def name_last_first_to_full(s: str) -> str:
    """Convert 'Last, First Middle' -> 'First Middle Last'."""
    if not isinstance(s, str) or not s.strip():
        return ""
    if not NAME_SPLIT_COMMA.search(s):
        return s.strip()
    last, rest = NAME_SPLIT_COMMA.split(s, maxsplit=1)
    rest = rest.strip()
    last = last.strip()
    if not rest:
        return last
    return f"{rest} {last}".strip()

def split_family_given_from_roster(r: pd.Series) -> Tuple[str, str, str]:
    """
    Return (family, given, full) using roster columns:
    - Prefer "Author's family name" and "Author's given name" if present
    - Else derive from "Name" ("Last, First ...")
    """
    fam = str(r.get("Author's family name", "")).strip()
    giv = str(r.get("Author's given name", "")).strip()
    full = str(r.get("Authors full name", "")).strip() or str(r.get("Authors Full Name", "")).strip()
    if fam and giv:
        if not full:
            full = f"{giv} {fam}".strip()
        return fam, giv, full

    # Derive from Name
    nm = str(r.get("Name", "")).strip()
    if nm and NAME_SPLIT_COMMA.search(nm):
        last, rest = NAME_SPLIT_COMMA.split(nm, maxsplit=1)
        last = last.strip()
        rest = rest.strip()
        fam = fam or last
        if rest:
            giv = giv or rest.split()[0]
            if not full:
                full = f"{rest} {last}".strip()
        else:
            full = full or last
        return fam, giv, full

    # Fallbacks
    return fam, giv, full

def normalize_title(s: str) -> str:
    """
    Normalize a journal title for matching:
    - lowercase
    - strip leading 'the '
    - remove content in parentheses
    - remove punctuation and extra spaces
    """
    if not s:
        return ""
    s = s.strip().lower()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"^the\s+", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def build_canonical_map(names: List[str]) -> Tuple[Dict[str, str], Set[str]]:
    """Return (normalized -> canonical label, set_of_all_norms). Includes ALIASES."""
    m: Dict[str, str] = {}
    for nm in names:
        clean = nm.replace("*", "").strip()
        m[normalize_title(clean)] = clean
    for ft_label, alias in ALIASES.items():
        canon = ft_label.strip()
        m[normalize_title(alias)] = canon
        if normalize_title(canon) not in m:
            m[normalize_title(canon)] = canon
    return m, set(m.keys())

def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Load inputs
    if not WORKS_CSV.exists():
        raise SystemExit(f"Cannot find works CSV at {WORKS_CSV}")
    if not ROSTER_CSV.exists():
        raise SystemExit(f"Cannot find roster CSV at {ROSTER_CSV}")
    if not MATCHES_CSV.exists():
        raise SystemExit(f"Cannot find matches CSV at {MATCHES_CSV}")

    works = pd.read_csv(WORKS_CSV, dtype=str).fillna("")
    roster = pd.read_csv(ROSTER_CSV, dtype=str).fillna("")
    matches = pd.read_csv(MATCHES_CSV, dtype=str).fillna("")

    # Prepare name helpers on roster
    if "Authors full name" not in roster.columns and "Authors Full Name" not in roster.columns:
        roster["Authors full name"] = roster.get("Name", "").apply(name_last_first_to_full)

    # Build mapping from roster "Name" (Last, First...) to openalex_id via matches.csv
    # matches.csv has "faculty_name" (which is exactly roster "Name") and "openalex_id"
    fac_to_oaid = dict(zip(matches.get("faculty_name", []), matches.get("openalex_id", [])))

    # Build canonical maps for FT sets
    ft50_map, _ = build_canonical_map(FT50)
    ft11_map, _ = build_canonical_map(FT11)

    # Per-author counters keyed by Authors Full Name (as present in works CSV)
    per_author_ft50 = defaultdict(Counter)
    per_author_ft11 = defaultdict(Counter)
    per_author_total_works = Counter()  # total number of works per author (with non-empty article title)
    global_ft50_totals = Counter()
    global_ft11_totals = Counter()
    global_others = Counter()

    # Count over works
    for _, row in works.iterrows():
        author_full = row.get("Authors full name", "").strip() or row.get("Authors Full Name", "").strip()
        title = row.get("article title", "").strip()
        jname = row.get("journal name", "").strip()
        if not author_full:
            continue
        # Count "amount of works" ONLY if there is a real work (has a title)
        if title:
            per_author_total_works[author_full] += 1

        if not jname:
            continue
        norm = normalize_title(jname)
        if norm in ft50_map:
            canon = ft50_map[norm]
            per_author_ft50[author_full][canon] += 1
            global_ft50_totals[canon] += 1
        elif norm in ft11_map:
            canon = ft11_map[norm]
            per_author_ft11[author_full][canon] += 1
            global_ft11_totals[canon] += 1
        else:
            global_others[jname] += 1

    # Build author matrix starting from roster order
    out_rows = []
    for _, r in roster.iterrows():
        # Resolve names
        fam, giv, full = split_family_given_from_roster(r)
        # OpenAlex ID via roster Name -> matches map
        roster_name = str(r.get("Name", "")).strip()
        openalex_id = fac_to_oaid.get(roster_name, "")

        # Per-author counts
        c50 = per_author_ft50.get(full, Counter())
        c11 = per_author_ft11.get(full, Counter())
        total_works = int(per_author_total_works.get(full, 0))

        row_out = {
            "Author Family Name": fam,
            "Authors Given Name": giv,
            "Authors Full Name": full,
            "Open Alex ID": openalex_id,
            "The Amount of Works": total_works,
        }
        # Add FT50 columns
        for label in FT50:
            row_out[label] = int(c50.get(label, 0))
        # Add FT11 columns
        for label in FT11:
            row_out[label] = int(c11.get(label, 0))

        out_rows.append(row_out)

    # Ensure exact column order
    author_cols = AUTHOR_OUT_COLS + FT50 + FT11
    author_df = pd.DataFrame(out_rows, columns=author_cols)
    author_df.to_csv(AUTHOR_MATRIX_CSV, index=False)
    print(f"✅ Wrote per-author matrix: {AUTHOR_MATRIX_CSV}")

    # Build totals including zeros for all FT50 and FT11
    totals_rows = []

    # FT50: include zeroes
    for label in FT50:
        totals_rows.append({
            "category": "FT50",
            "journal_name": label,
            "total_count": int(global_ft50_totals.get(label, 0))
        })

    # FT11: include zeroes
    for label in FT11:
        totals_rows.append({
            "category": "FT11-extra",
            "journal_name": label,
            "total_count": int(global_ft11_totals.get(label, 0))
        })

    # Others actually observed (sorted by count desc)
    for j, c in global_others.most_common():
        totals_rows.append({
            "category": "Other",
            "journal_name": j,
            "total_count": int(c)
        })

    totals_df = pd.DataFrame(totals_rows, columns=["category", "journal_name", "total_count"])
    totals_df.to_csv(JOURNAL_TOTALS_CSV, index=False)
    print(f"✅ Wrote global journal totals (with zeros for FT sets): {JOURNAL_TOTALS_CSV}")


if __name__ == "__main__":
    main()