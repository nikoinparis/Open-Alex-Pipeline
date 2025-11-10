#!/usr/bin/env python3
"""
openalex_fetch_works.py  (DATE RANGE NOW ACCEPTS YEAR–MONTH–DAY)
-----------------------------------------------------------------
Reads ./output/openalex_matches.csv and fetches all works for each matched
author from OpenAlex within a configurable date range.

OUTPUT (one row per (author, work) — or one blank work row if none found):
Column order EXACTLY:

1)  Author's family name
2)  Authors given name
3)  Authors full name
4)  article title
5)  article publish year
6)  article publish month        <-- full month name (e.g., "January")
7)  journal name                 <-- source (e.g., "Journal of Finance")
8)  journal volume
9)  journal issue
10) work doi
11) is open access               <-- "True"/"False"

How to run:
    python openalex_fetch_works.py

Requirements:
    pip install requests pandas
"""

from __future__ import annotations

import calendar
import json
import re
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd
import requests

# ───────────────────────── CONFIG ─────────────────────────
CONTACT_EMAIL = "YOUR_EMAIL@berkeley.edu"   # <-- set a real email (OpenAlex requires this)
USER_AGENT    = f"Haas-FT-UCB-WorksFetcher/1.3 (mailto:{CONTACT_EMAIL})"

# 👉 EDIT THESE TWO STRINGS (YYYY-MM-DD). Use None for TO_DATE to mean "today".
FROM_DATE = "2022-01-01"     # inclusive
TO_DATE: Optional[str] = None  # e.g., "2025-12-31" or None for today

PER_PAGE = 200
SLEEP_BETWEEN_REQUESTS = 0.15
RETRIES = 3
TIMEOUT = 40

MATCHES_CSV = Path("./output/openalex_matches.csv")
OUTPUT_DIR  = Path("./output")
CACHE_DIR   = Path("./cache")
RAW_JSONL   = CACHE_DIR / "openalex_works_raw.jsonl"
OPENALEX_WORKS = "https://api.openalex.org/works"
# ──────────────────────────────────────────────────────────


# ───────────────────────── MODELS ─────────────────────────
@dataclass
class AuthorRow:
    faculty_name: str       # from roster (e.g., "Anderson, Cameron")
    openalex_id: str        # full URL like https://openalex.org/Axxxx
    display_name: str       # OpenAlex display name (fallback)
# ──────────────────────────────────────────────────────────


# ──────────────────────── HELPERS ────────────────────────
def build_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT})
    return s

def _iso_or_die(s: str) -> str:
    """Validate YYYY-MM-DD and return it back; raise if invalid."""
    datetime.strptime(s, "%Y-%m-%d")  # will raise if bad
    return s

def _date_bounds() -> Tuple[str, str]:
    """Return (from_date, to_date) as YYYY-MM-DD strings."""
    if not FROM_DATE:
        raise SystemExit("FROM_DATE must be set (YYYY-MM-DD).")
    frm = _iso_or_die(FROM_DATE)
    if TO_DATE is None or str(TO_DATE).strip() == "":
        to_str = date.today().strftime("%Y-%m-%d")
    else:
        to_str = _iso_or_die(str(TO_DATE).strip())
    return frm, to_str

def _author_id_short(openalex_id: str) -> str:
    return (openalex_id or "").split("/")[-1]

def load_matches() -> List[AuthorRow]:
    if not MATCHES_CSV.exists():
        raise SystemExit(f"Cannot find {MATCHES_CSV}. Run the matcher first.")
    df = pd.read_csv(MATCHES_CSV)
    required = {"faculty_name", "openalex_id", "display_name"}
    if not required.issubset(df.columns):
        raise SystemExit(f"{MATCHES_CSV} missing columns {required}. Found: {list(df.columns)}")
    rows: List[AuthorRow] = []
    for _, r in df.iterrows():
        rows.append(AuthorRow(
            faculty_name=str(r["faculty_name"]),
            openalex_id=str(r["openalex_id"]),
            display_name=str(r.get("display_name", "")),
        ))
    return rows

def fetch_works_for_author(sess: requests.Session, author_id_short: str,
                           from_date: str, to_date: str) -> Iterable[Dict]:
    """
    Cursor-paginate all works for an author within [from_date, to_date] (YYYY-MM-DD).
    Yields full work JSON objects (we keep a raw JSONL audit).
    """
    params = {
        "filter": f"author.id:{author_id_short},from_publication_date:{from_date},to_publication_date:{to_date}",
        "per_page": PER_PAGE,
        "cursor": "*",
        "mailto": CONTACT_EMAIL,
    }
    while True:
        for attempt in range(RETRIES):
            try:
                r = sess.get(OPENALEX_WORKS, params=params, timeout=TIMEOUT)
                if r.status_code == 200:
                    data = r.json() or {}
                    results = data.get("results", []) or []
                    for w in results:
                        yield w
                    nxt = data.get("meta", {}).get("next_cursor")
                    if not nxt: return
                    params["cursor"] = nxt
                    time.sleep(SLEEP_BETWEEN_REQUESTS)
                    break
                else:
                    time.sleep(1 + attempt)
            except requests.RequestException:
                time.sleep(1 + attempt)
        else:
            return

# Prefer the roster’s "Last, First Middle..." for the requested author columns.
NAME_SPLIT_COMMA = re.compile(r"\s*,\s*")

def parse_author_name(preferred: str, fallback_display: str) -> Tuple[str, str, str]:
    """
    Returns:
      (Author's family name, Authors given name, Authors full name)
    """
    family = given = full_name = ""

    name_src = (preferred or "").strip()
    if name_src and NAME_SPLIT_COMMA.search(name_src):
        # "Last, First Middle ..."
        parts = NAME_SPLIT_COMMA.split(name_src, maxsplit=1)
        family = parts[0].strip()
        rest = (parts[1].strip() if len(parts) > 1 else "")
        given = rest.split()[0] if rest else ""
        full_name = f"{rest} {family}".strip() if rest else family
    else:
        # Fallback: "First Middle Last"
        disp = (fallback_display or "").strip()
        if disp:
            toks = [t for t in disp.split() if t]
            if len(toks) >= 2:
                family = toks[-1]
                given = toks[0]
                full_name = disp
            else:
                family = disp
                full_name = disp

    return family, given, full_name

def clean_doi(doi: Optional[str]) -> str:
    if not doi: return ""
    d = doi.strip()
    if d.lower().startswith("https://doi.org/"): d = d[len("https://doi.org/"):]
    if d.lower().startswith("http://doi.org/"):  d = d[len("http://doi.org/"):]
    return d

def month_name_from_date(yyyy_mm_dd: Optional[str]) -> str:
    """
    Returns full month name ("January".."December") or "" if unknown.
    """
    if not yyyy_mm_dd: return ""
    parts = yyyy_mm_dd.split("-")
    if len(parts) >= 2 and parts[1].isdigit():
        m = int(parts[1])
        if 1 <= m <= 12:
            return calendar.month_name[m]
    return ""

def source_display_name(work: Dict) -> str:
    """
    Return the 'source' (journal/conference) display_name.
    Prefer host_venue.display_name; fallback to primary_location.source.display_name.
    """
    host = work.get("host_venue") or {}
    if host.get("display_name"):
        return host["display_name"]
    src = ((work.get("primary_location") or {}).get("source") or {})
    return src.get("display_name") or ""

def flatten_to_requested_columns(author: AuthorRow, w: Dict) -> Dict[str, str]:
    """
    Build EXACTLY the columns (names & order) requested by the user (without middle initials).
    """
    family, given, full_name = parse_author_name(author.faculty_name, author.display_name)

    ids    = w.get("ids") or {}
    biblio = w.get("biblio") or {}
    oa     = w.get("open_access") or {}

    title  = w.get("display_name") or ""
    pub_y  = w.get("publication_year") or ""
    pub_d  = w.get("publication_date") or ""
    pub_m  = month_name_from_date(pub_d)

    return {
        "Author's family name": family or "",
        "Authors given name": given or "",
        "Authors full name": full_name or (author.display_name or "").strip(),
        "article title": title,
        "article publish year": pub_y,
        "article publish month": pub_m,
        "journal name": source_display_name(w),
        "journal volume": (biblio.get("volume") or ""),
        "journal issue": (biblio.get("issue") or ""),
        "work doi": clean_doi(ids.get("doi")),
        "is open access": str(bool(oa.get("is_oa"))),
    }

def blank_row_for_author(author: AuthorRow) -> Dict[str, str]:
    family, given, full_name = parse_author_name(author.faculty_name, author.display_name)
    return {
        "Author's family name": family or "",
        "Authors given name": given or "",
        "Authors full name": full_name or (author.display_name or "").strip(),
        "article title": "",
        "article publish year": "",
        "article publish month": "",
        "journal name": "",
        "journal volume": "",
        "journal issue": "",
        "work doi": "",
        "is open access": "",
    }
# ──────────────────────────────────────────────────────────


def main() -> None:
    if "YOUR_EMAIL@berkeley.edu" in CONTACT_EMAIL:
        print("⚠️  Set CONTACT_EMAIL to a real address (OpenAlex requires mailto).")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    from_date, to_date = _date_bounds()
    out_csv = OUTPUT_DIR / f"openalex_works_{from_date}_to_{to_date}.csv"

    authors = load_matches()
    print(f"📥 Loaded {len(authors)} authors from {MATCHES_CSV.name}")
    print(f"🗓️  Date range: {from_date} → {to_date}")
    print(f"📝 Output CSV:  {out_csv}")

    sess = build_session()
    rows_out: List[Dict[str, str]] = []

    with open(RAW_JSONL, "w", encoding="utf-8") as rawf:
        for i, a in enumerate(authors, 1):
            aid_short = _author_id_short(a.openalex_id)
            print(f"[{i}/{len(authors)}] {a.faculty_name} → {aid_short}")

            any_rows = False
            for w in fetch_works_for_author(sess, aid_short, from_date, to_date):
                rawf.write(json.dumps({"faculty_name": a.faculty_name, "work": w}, ensure_ascii=False) + "\n")
                rows_out.append(flatten_to_requested_columns(a, w))
                any_rows = True

            if not any_rows:
                rows_out.append(blank_row_for_author(a))

            time.sleep(SLEEP_BETWEEN_REQUESTS)

    # Ensure exact column order
    col_order = [
        "Author's family name",
        "Authors given name",
        "Authors full name",
        "article title",
        "article publish year",
        "article publish month",
        "journal name",
        "journal volume",
        "journal issue",
        "work doi",
        "is open access",
    ]

    df = pd.DataFrame(rows_out, columns=col_order)
    df.to_csv(out_csv, index=False, encoding="utf-8")
    print("\n✅ Done.")
    print(f"→ Works CSV: {out_csv}")
    print(f"→ Raw JSONL: {RAW_JSONL}")

if __name__ == "__main__":
    main()