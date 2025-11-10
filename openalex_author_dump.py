#!/usr/bin/env python3
"""
openalex_author_dump.py
-----------------------
Fetch and print the FULL OpenAlex author object for a given author ID,
and also write it to a JSON file for easy copy/paste or sharing.

How to run:
    python openalex_author_dump.py A5086990639
    # or just: python openalex_author_dump.py   (you'll be prompted)

Notes:
- Replace CONTACT_EMAIL with a real address you control. OpenAlex requires
  an identifying User-Agent and a mailto parameter, otherwise you may get 403.
- Pass either a bare ID like 'A5086990639' or a full URL like
  'https://openalex.org/A5086990639'.
"""

import json
import sys
from typing import Dict

import requests

BASE = "https://api.openalex.org"
CONTACT_EMAIL = "YOUR_EMAIL@berkeley.edu"  # <-- PUT A REAL EMAIL HERE
UA = {"User-Agent": f"Haas-FT-AuthorDump/1.0 (mailto:{CONTACT_EMAIL})"}

UC_BERKELEY_ROR_ID = "01an7q238"  # https://ror.org/01an7q238


def is_ucb_institution(inst: Dict) -> bool:
    ror = (inst or {}).get("ror", "") or ""
    if UC_BERKELEY_ROR_ID in ror.lower():
        return True
    name = ((inst or {}).get("display_name") or "").lower()
    return "university of california, berkeley" in name


def fetch_author(author_id: str) -> Dict:
    """Fetch the FULL author object from OpenAlex (no select: everything)."""
    key = author_id.split("/")[-1]
    url = f"{BASE}/authors/{key}"
    params = {"mailto": CONTACT_EMAIL}
    r = requests.get(url, params=params, headers=UA, timeout=40)
    r.raise_for_status()
    return r.json()


def print_summary(a: Dict) -> None:
    """Pretty summary to screen (kept short), before dumping full JSON."""
    print("=" * 90)
    print("OpenAlex ID:        ", a.get("id"))
    print("Display name:       ", a.get("display_name"))
    print("Works count:        ", a.get("works_count"))
    print("H-index / i10-index:", a.get("h_index"), "/", a.get("i10_index"))

    lki = a.get("last_known_institution") or {}
    if lki:
        mark = "  <-- UC Berkeley ✅" if is_ucb_institution(lki) else ""
        print("Current institution:", f"{lki.get('display_name')} ({lki.get('ror')}){mark}")
    else:
        print("Current institution: —")

    affs = a.get("affiliations") or []
    print(f"Affiliations (count={len(affs)}):")
    for i, aff in enumerate(affs[:30], 1):  # only print first 30
        inst = (aff or {}).get("institution") or {}
        years = (aff or {}).get("years") or []
        mark = "  <-- UC Berkeley ✅" if is_ucb_institution(inst) else ""
        print(f"  {i:>2}. {inst.get('display_name')} ({inst.get('ror')}) years={years}{mark}")
    print("=" * 90)
    print()


def main():
    # 1) Determine which author to fetch
    if len(sys.argv) >= 2 and sys.argv[1].strip():
        author_id = sys.argv[1].strip()
    else:
        default_id = "A5086990639"  # Solène Delecourt
        author_id = input(f"Enter OpenAlex Author ID (default: {default_id}): ").strip() or default_id

    # 2) Fetch full record
    try:
        data = fetch_author(author_id)
    except requests.HTTPError as e:
        print("\nHTTPError:", e)
        print("Tip: Set CONTACT_EMAIL to a real address and ensure your network allows HTTPS traffic.")
        sys.exit(1)

    # 3) Quick summary then full JSON
    print_summary(data)

    # 4) Dump full JSON to screen (pretty) and to file
    pretty = json.dumps(data, indent=2, ensure_ascii=False)
    print(pretty)

    # write to file for sharing
    bare = author_id.split("/")[-1]
    out_path = f"author_{bare}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(pretty)
    print(f"\nSaved full author JSON to: {out_path}")


if __name__ == "__main__":
    main()