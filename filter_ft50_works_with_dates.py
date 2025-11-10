#!/usr/bin/env python3
"""
filter_ft50_works_with_dates.py  (robust author matching; handles middle initials)
---------------------------------------------------------------------------------
• Filters OpenAlex works to FT Top-50 (+ proceedings variants) within a Year–Month range.
• Matches authors by a normalized (given, family) key that ignores middle initials.
• Adds a blank row for every roster faculty with ZERO FT50 works (family/given filled).
• Adds clickable DOI links and an OpenAlex profile column.
• Sorts the final CSV alphabetically by family name.
"""

from __future__ import annotations

import re
import calendar
from pathlib import Path
from typing import Dict, List, Tuple, Set, Optional

import pandas as pd

# ───────────────────── CONFIG (edit if needed) ─────────────────────
WORKS_CSV    = Path("./output/openalex_works_2022-01-01_to_2025-11-09.csv")
MATCHES_CSV  = Path("./output/openalex_matches.csv")   # faculty_name, display_name, openalex_id
ROSTER_CANDIDATES = [
    Path("2022-2026 Faculty List.csv"),
    Path("(Master) FT Survey Analysis - Financial Times Research Survey Recommedation Data - Jenny (11-7-2025)  - 2022-2026 Faculty List.csv"),
]
OUTPUT_CSV   = Path("./output/openalex_works_ft50_only_2023-01_to_2025-05.csv")

# Date range (inclusive)
FROM_YEAR, FROM_MONTH = 2023, 1
TO_YEAR,   TO_MONTH   = 2025, 5

# Expected columns in WORKS_CSV
COL_FAMILY = "Author's family name"
COL_GIVEN  = "Authors given name"
COL_FULL   = "Authors full name"
COL_TITLE  = "article title"
COL_YEAR   = "article publish year"
COL_MONTH  = "article publish month"     # "January"
COL_JOUR   = "journal name"
COL_DOI    = "work doi"

# Columns in MATCHES_CSV
COL_MATCH_FACULTY = "faculty_name"   # roster “Last, First …”
COL_MATCH_DISPLAY = "display_name"   # OpenAlex display name “First Middle Last”
COL_MATCH_ID      = "openalex_id"    # https://openalex.org/Axxxx

# FT Top-50 (canonical labels)
FT50 = [
    "Academy of Management Journal","Academy of Management Review",
    "Accounting, Organizations and Society","Administrative Science Quarterly",
    "American Economic Review","Contemporary Accounting Research","Econometrica",
    "Entrepreneurship Theory and Practice","Harvard Business Review","Human Relations",
    "Human Resource Management","Information Systems Research",
    "Journal of Accounting and Economics","Journal of Accounting Research",
    "Journal of Applied Psychology","Journal of Business Ethics",
    "Journal of Business Venturing","Journal of Consumer Psychology",
    "Journal of Consumer Research","Journal of Finance",
    "Journal of Financial and Quantitative Analysis","Journal of Financial Economics",
    "Journal of International Business Studies","Journal of Management",
    "Journal of Management Information Systems","Journal of Management Studies",
    "Journal of Marketing","Journal of Marketing Research","Journal of Operations Management",
    "Journal of Political Economy","Journal of the Academy of Marketing Science",
    "Management Science","Manufacturing and Service Operations Management",
    "Marketing Science","MIS Quarterly","Operations Research","Organization Science",
    "Organization Studies","Organizational Behavior and Human Decision Processes",
    "Production and Operations Management","Quarterly Journal of Economics","Research Policy",
    "Review of Accounting Studies","Review of Economic Studies","Review of Finance",
    "Review of Financial Studies","Sloan Management Review","Strategic Entrepreneurship Journal",
    "Strategic Management Journal","The Accounting Review",
]

ALIASES: Dict[str, str] = {
    "MIT Sloan Management Review": "Sloan Management Review",
}

PROCEEDINGS_HINTS = ["proceedings","conference proceedings","annual meeting proceedings"]

# ───────────────────────── name utilities ─────────────────────────
_name_norm_rx = re.compile(r"[^a-z]+")

def normalize_person_name(full: str) -> Tuple[str, str]:
    if not isinstance(full, str) or not full.strip():
        return "", ""
    toks = [t for t in full.strip().split() if t]
    # remove 1-letter initials (with or without dots)
    clean_tok = lambda t: _name_norm_rx.sub("", t.lower())
    toks = [t for t in toks if len(clean_tok(t)) > 1]
    if len(toks) == 0:
        return "", ""
    if len(toks) == 1:
        t = clean_tok(toks[0])
        return t, t
    given = clean_tok(toks[0]); family = clean_tok(toks[-1])
    return given, family

def normalize_family_given(family: str, given: str) -> Tuple[str, str]:
    f = _name_norm_rx.sub("", (family or "").lower())
    g = _name_norm_rx.sub("", (given or "").lower())
    return g, f  # (given, family)

def name_last_first_to_given_family(s: str) -> Tuple[str, str]:
    if not isinstance(s, str) or not s.strip():
        return "", ""
    if "," in s:
        last, rest = s.split(",", 1)
        last = last.strip(); rest = rest.strip()
        given = (rest.split()[0].strip() if rest else "")
        return normalize_family_given(last, given)
    return normalize_person_name(s)

# ───────────────────────── journal utilities ─────────────────────────
_norm_cache: Dict[str, str] = {}

def normalize_title(s: str) -> str:
    if not s: return ""
    if s in _norm_cache: return _norm_cache[s]
    t = s.strip().lower()
    t = re.sub(r"\([^)]*\)", " ", t)
    t = re.sub(r"^the\s+", "", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    _norm_cache[s] = t
    return t

def build_ft_maps(ft_list: List[str], aliases: Dict[str, str]) -> Tuple[Dict[str, str], Set[str]]:
    norm_to_canon: Dict[str, str] = {}
    canon_norms: Set[str] = set()
    for label in ft_list:
        canon = label.strip(); n = normalize_title(canon)
        norm_to_canon[n] = canon; canon_norms.add(n)
    for alias, canon in aliases.items():
        norm_to_canon[normalize_title(alias)] = canon
        canon_norms.add(normalize_title(canon))
    return norm_to_canon, canon_norms

def is_ft50_or_proceedings(src: str,
                           norm_to_canon: Dict[str, str],
                           canon_norms: Set[str],
                           proceedings_hints: List[str]) -> bool:
    if not src: return False
    norm_src = normalize_title(src)
    if norm_src in norm_to_canon: return True
    for canon in canon_norms:
        if canon in norm_src:
            for hint in proceedings_hints:
                if normalize_title(hint) in norm_src:
                    return True
    return False

# ───────────────────────── date utilities ─────────────────────────
MONTH_NAME_TO_NUM = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTH_ABBR_TO_NUM = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}

def month_to_num(mstr: str) -> Optional[int]:
    if not isinstance(mstr, str) or not mstr.strip(): return None
    s = mstr.strip().lower()
    return MONTH_NAME_TO_NUM.get(s) or MONTH_ABBR_TO_NUM.get(s)

def within_range(y: str, m: str, y0: int, m0: int, y1: int, m1: int) -> bool:
    try: yr = int(y)
    except Exception: return False
    mn = month_to_num(m)  # may be None
    if y0 < yr < y1: return True
    if yr == y0: return (mn or 12) >= m0
    if yr == y1: return (mn or 1)  <= m1
    return False

# ───────────────────────── helpers ─────────────────────────
def doi_to_url(doi: str) -> str:
    d = (doi or "").strip()
    if not d: return ""
    low = d.lower()
    if low.startswith("https://doi.org/"): return d
    if low.startswith("http://doi.org/"):  return "https://" + d[7:]
    return f"https://doi.org/{d}"

def pick_roster_csv() -> Path:
    for p in ROSTER_CANDIDATES:
        if p.exists(): return p
    for p in sorted(Path(".").glob("*.csv")):
        return p
    raise SystemExit("Could not locate a roster CSV.")

def dedupe_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Drop duplicate-named columns, keeping the first occurrence."""
    if df.columns.duplicated().any():
        df = df.loc[:, ~df.columns.duplicated()].copy()
    return df

def main():
    if not WORKS_CSV.exists():   raise SystemExit(f"Cannot find works CSV at: {WORKS_CSV}")
    if not MATCHES_CSV.exists(): raise SystemExit(f"Cannot find matches CSV at: {MATCHES_CSV}")

    roster_csv = pick_roster_csv()

    works   = pd.read_csv(WORKS_CSV, dtype=str).fillna("")
    matches = pd.read_csv(MATCHES_CSV, dtype=str).fillna("")
    roster  = pd.read_csv(roster_csv, dtype=str).fillna("")

    works = dedupe_columns(works)  # safety net

    # Build FT maps
    norm_to_canon, canon_norms = build_ft_maps(FT50, ALIASES)

    # Ensure needed columns exist
    need_cols = [COL_FAMILY, COL_GIVEN, COL_FULL, COL_TITLE, COL_YEAR, COL_MONTH, COL_JOUR, COL_DOI]
    for c in need_cols:
        if c not in works.columns:
            raise SystemExit(f"Input works CSV must contain '{c}'. Found: {list(works.columns)}")

    # Normalized name keys for works (ignore middle initials)
    w_gkeys, w_fkeys = [], []
    for _, r in works.iterrows():
        gk, fk = normalize_family_given(r.get(COL_FAMILY, ""), r.get(COL_GIVEN, ""))[::-1]
        if not gk or not fk:
            gk, fk = normalize_person_name(r.get(COL_FULL, ""))
        w_gkeys.append(gk); w_fkeys.append(fk)
    works["_given_key"]  = w_gkeys
    works["_family_key"] = w_fkeys

    # FT + date masks
    ft_mask = works[COL_JOUR].apply(lambda s: is_ft50_or_proceedings(s, norm_to_canon, canon_norms, PROCEEDINGS_HINTS))
    date_mask = works.apply(lambda r: within_range(str(r.get(COL_YEAR, "")),
                                                  str(r.get(COL_MONTH, "")),
                                                  FROM_YEAR, FROM_MONTH, TO_YEAR, TO_MONTH), axis=1)
    filtered = works[ft_mask & date_mask].copy()
    filtered = dedupe_columns(filtered)  # safety net

    # DOI → clickable
    filtered[COL_DOI] = filtered[COL_DOI].apply(doi_to_url)

    # Build name-key → OpenAlex map
    namekey_to_openalex: Dict[Tuple[str, str], str] = {}
    for _, r in matches.iterrows():
        disp = str(r.get(COL_MATCH_DISPLAY, "")).strip()
        oid  = str(r.get(COL_MATCH_ID, "")).strip()
        gk, fk = normalize_person_name(disp)
        if gk and fk and oid and (gk, fk) not in namekey_to_openalex:
            namekey_to_openalex[(gk, fk)] = oid
    for _, r in matches.iterrows():
        fac = str(r.get(COL_MATCH_FACULTY, "")).strip()
        oid = str(r.get(COL_MATCH_ID, "")).strip()
        gk, fk = name_last_first_to_given_family(fac)
        if gk and fk and oid and (gk, fk) not in namekey_to_openalex:
            namekey_to_openalex[(gk, fk)] = oid

    # Attach/ensure single 'openalex profile' column (no duplicates)
    openalex_links = [namekey_to_openalex.get((gk, fk), "") for gk, fk in zip(filtered["_given_key"], filtered["_family_key"])]
    if "openalex profile" in filtered.columns:
        filtered = filtered.drop(columns=["openalex profile"])
    # Place right after DOI
    cols = filtered.columns.tolist()
    insert_at = cols.index(COL_DOI) + 1
    filtered.insert(insert_at, "openalex profile", openalex_links)
    filtered = dedupe_columns(filtered)

    # Set of authors who have FT50 rows
    have_ft50_keys = set(zip(filtered["_given_key"], filtered["_family_key"]))

    # Build roster rows (for blanks)
    roster_rows = []
    for _, r in roster.iterrows():
        fam = str(r.get("Author's family name", "") or r.get("Authors family name", "")).strip()
        giv = str(r.get("Author's given name", "") or r.get("Authors given name", "")).strip()
        full = str(r.get("Authors full name", "") or r.get("Authors Full Name", "")).strip()
        if (not fam or not giv) and r.get("Name", ""):
            last_first = str(r["Name"]).strip()
            gk_tmp, fk_tmp = name_last_first_to_given_family(last_first)
            if not fam and "," in last_first:
                fam = last_first.split(",", 1)[0].strip()
            if not giv and "," in last_first:
                rest = last_first.split(",", 1)[1].strip()
                giv = rest.split()[0] if rest else giv
            if not full and "," in last_first:
                last, rest = last_first.split(",", 1)
                full = f"{rest.strip()} {last.strip()}".strip()

        gk, fk = normalize_family_given(fam, giv)[::-1]
        if not gk or not fk:
            gk, fk = normalize_person_name(full)
        openalex = namekey_to_openalex.get((gk, fk), "")

        roster_rows.append({
            "_given_key": gk, "_family_key": fk,
            COL_GIVEN: giv, COL_FAMILY: fam, COL_FULL: full if full else f"{giv} {fam}".strip(),
            "openalex profile": openalex,
        })

    roster_df = pd.DataFrame(roster_rows)
    roster_df = dedupe_columns(roster_df)

    # Build blanks for roster folks without FT50 rows
    missing_keys = {(r["_given_key"], r["_family_key"]) for _, r in roster_df.iterrows()} - have_ft50_keys
    blanks = []
    for _, rr in roster_df.iterrows():
        key = (rr["_given_key"], rr["_family_key"])
        if key in missing_keys:
            blanks.append({
                COL_FAMILY: rr[COL_FAMILY],
                COL_GIVEN: rr[COL_GIVEN],
                COL_FULL: rr[COL_FULL],
                COL_TITLE: "",
                COL_YEAR: "",
                COL_MONTH: "",
                COL_JOUR: "",
                COL_DOI: "",
                "openalex profile": rr["openalex profile"],
            })
    blanks_df = pd.DataFrame(blanks, columns=[COL_FAMILY, COL_GIVEN, COL_FULL, COL_TITLE,
                                              COL_YEAR, COL_MONTH, COL_JOUR, COL_DOI, "openalex profile"])

    # Final = filtered (real rows) + blanks
    final_df = pd.concat([
        filtered[[COL_FAMILY, COL_GIVEN, COL_FULL, COL_TITLE, COL_YEAR, COL_MONTH, COL_JOUR, COL_DOI, "openalex profile"]],
        blanks_df
    ], ignore_index=True)

    # Sort by last name, then given, then full
    final_df = final_df.sort_values([COL_FAMILY, COL_GIVEN, COL_FULL], kind="mergesort").reset_index(drop=True)

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    final_df.to_csv(OUTPUT_CSV, index=False)
    print(f"✅ Filtered to FT50 (+ proceedings) within {FROM_YEAR:04d}-{FROM_MONTH:02d} .. {TO_YEAR:04d}-{TO_MONTH:02d}")
    print(f"→ {OUTPUT_CSV} (includes blank rows for faculty with no FT50 papers)")
    

if __name__ == "__main__":
    main()