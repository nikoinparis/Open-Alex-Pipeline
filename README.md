OpenAlex UCB Faculty Pipeline
A small, composable toolkit to:
	1.	match a faculty roster to OpenAlex Authors (restricted to UC Berkeley),
	2.	fetch each author’s works over a date range,
	3.	optionally filter to FT Top-50 venues in a month window and add links, and
	4.	build per-author journal matrices and global journal totals.
Bonus: dump the full OpenAlex author record for auditing.

Table of Contents
	•	Features￼
	•	Repository Structure￼
	•	Quick Start￼
	•	End-to-End Workflow￼
	•	Scripts & Usage￼
	•	1) ￼openalex_match_roster.py￼
	•	2) ￼openalex_fetch_works.py￼
	•	3) ￼filter_ft50_works_with_dates.py￼ (optional)￼
	•	4) ￼openalex_publisher_pivot_v2.py￼
	•	Utility) ￼openalex_author_dump.py￼
	•	Configuration Cheat-Sheet￼
	•	Data Contracts (Columns)￼
	•	Pipeline Diagram￼
	•	Troubleshooting￼
	•	FAQ￼
	•	Contributing￼
	•	License￼
	•	Attribution￼

Features
	•	🔎 Roster → Author matching with UC Berkeley ROR filtering and name-overlap scoring
	•	⏳ Cursor-paginated works fetch with robust retries & audit logs
	•	📰 FT50 filter (plus common aliases & proceedings hints) with date windowing
	•	📊 Clean per-author matrix and global totals ready for reporting
	•	🧾 Full-fidelity author JSON dumps for spot checks
	•	🧱 Opinionated output schemas & stable column order for easy downstream use

Repository Structure
.
├─ openalex_match_roster.py              # Step 1: roster → OpenAlex authors (UCB only)
├─ openalex_fetch_works.py               # Step 2: fetch works for matched authors
├─ filter_ft50_works_with_dates.py       # Step 3 (opt): FT50 + month window + links
├─ openalex_publisher_pivot_v2.py        # Step 4: per-author matrix & global totals
├─ openalex_author_dump.py               # Utility: full author object dump
├─ output/                               # Script outputs (CSV)
└─ cache/                                # Raw JSONL audit logs

Quick Start
# 0) Python & deps
python3 --version            # 3.9+
python -m pip install -r <(cat <<'EOF'
requests
pandas
EOF
)

# 1) Set contact email (required by OpenAlex) in the scripts:
#    CONTACT_EMAIL = "your.name@berkeley.edu"

# 2) Put your roster CSV in the repo root (prefer a name containing "Faculty List")
#    Needs a "Name" column ("Last, First …"); scripts can also derive it from given/family columns.

# 3) Run the pipeline
python openalex_match_roster.py
python openalex_fetch_works.py
# (optional)
python filter_ft50_works_with_dates.py
python openalex_publisher_pivot_v2.py

End-to-End Workflow
	1.	Match the roster to OpenAlex authors (UCB only) → output/openalex_matches.csv
	2.	Fetch works for each author within [FROM_DATE, TO_DATE] → output/openalex_works_*.csv
	3.	(Optional) Filter works to FT50 (+ proceedings) within a month window and add links
	4.	Pivot to per-author FT counts and global totals for reporting

  Scripts & Usage

1) openalex_match_roster.py

Match roster names to OpenAlex authors, restricted to UC Berkeley by ROR.

Inputs
	•	./<your roster>.csv (prefers files containing “Faculty List”)

Edit
	•	CONTACT_EMAIL at top of file

Run
python openalex_match_roster.py

Outputs
	•	./output/openalex_matches.csv
faculty_name, openalex_id, display_name, works_count, ucb_affiliation
	•	./output/openalex_not_found.csv
	•	./cache/openalex_candidates.jsonl (raw candidates per query)

⸻

2) openalex_fetch_works.py

Fetch works per matched author in a full date range (YYYY-MM-DD to YYYY-MM-DD).

Edit
	•	CONTACT_EMAIL
	•	FROM_DATE, TO_DATE (use None for “today”)

Run
python openalex_fetch_works.py 

Outputs
	•	./output/openalex_works_<from>_to_<to>.csv (fixed column order; see below)
	•	./cache/openalex_works_raw.jsonl (raw works for auditing)

⸻

3) filter_ft50_works_with_dates.py (optional)

Filter the works to FT Top-50 (plus common aliases & proceedings-like strings) and an inclusive month window; convert DOIs to clickable URLs and insert an OpenAlex profile column.

Edit
	•	WORKS_CSV → the works CSV from Step 2
	•	MATCHES_CSV → ./output/openalex_matches.csv
	•	OUTPUT_CSV → desired output filename
	•	FROM_YEAR, FROM_MONTH, TO_YEAR, TO_MONTH

Run
python filter_ft50_works_with_dates.py

Output
	•	./output/openalex_works_ft50_only_YYYY-MM_to_YYYY-MM.csv

⸻

4) openalex_publisher_pivot_v2.py

Build a per-author FT matrix and a global totals table. You can point it at the full works CSV or the FT-filtered CSV if you only care about FT venues.

Edit
	•	ROSTER_CSV → your roster (e.g., "2022-2026 Faculty List.csv")
	•	MATCHES_CSV → ./output/openalex_matches.csv
	•	WORKS_CSV → a works CSV (from Step 2 or Step 3)

Run
python openalex_publisher_pivot_v2.py

Outputs
	•	./output/ft_author_journal_matrix.csv
	•	./output/ft_journal_totals.csv

⸻

Utility) openalex_author_dump.py

Fetch and save the full OpenAlex author object for a given ID.

Edit
	•	CONTACT_EMAIL

Run
python openalex_author_dump.py A5086990639
# …or:
python openalex_author_dump.py
# then follow the prompt

Output
	•	./author_A5086990639.json (+ a concise summary in the terminal)

⸻

Configuration Cheat-Sheet
Script
Key Knobs
openalex_match_roster.py
CONTACT_EMAIL, PER_PAGE, SLEEP_BETWEEN_REQUESTS, RETRIES
openalex_fetch_works.py
CONTACT_EMAIL, FROM_DATE, TO_DATE, PER_PAGE, RETRIES, SLEEP_BETWEEN_REQUESTS
filter_ft50_works_with_dates.py
WORKS_CSV, MATCHES_CSV, OUTPUT_CSV, FROM_YEAR/MONTH, TO_YEAR/MONTH, alias map
openalex_publisher_pivot_v2.py
ROSTER_CSV, MATCHES_CSV, WORKS_CSV, FT lists & alias map
openalex_author_dump.py
CONTACT_EMAIL

Data Contracts (Columns)

Works CSV (Step 2; exact order)
	1.	Author's family name
	2.	Authors given name
	3.	Authors full name
	4.	article title
	5.	article publish year
	6.	article publish month (full month name)
	7.	journal name
	8.	journal volume
	9.	journal issue
	10.	work doi (bare in Step 2; URL in Step 3)
	11.	is open access (“True”/“False”)

Per-Author Matrix (Step 4)
	•	Author Family Name, Authors Given Name, Authors Full Name, Open Alex ID, The Amount of Works, then one column per FT50 and FT11 venue label.

Journal Totals (Step 4)
	•	category (FT50, FT11-extra, Other)
	•	journal_name
	•	total_count

Pipeline Diagram
flowchart LR
    R[Roster CSV\n(Name or Given/Family)] -->|Step 1| M[openalex_match_roster.py\n→ openalex_matches.csv\n→ openalex_not_found.csv\n→ candidates.jsonl]
    M -->|Step 2| W[openalex_fetch_works.py\n→ openalex_works_<from>_to_<to>.csv\n→ works_raw.jsonl]
    W -->|Step 3 (optional)| F[filter_ft50_works_with_dates.py\n→ openalex_works_ft50_only_YYYY-MM_to_YYYY-MM.csv]
    W -->|Step 4| P[openalex_publisher_pivot_v2.py\n→ ft_author_journal_matrix.csv\n→ ft_journal_totals.csv]
    F -->|Step 4 (alt input)| P
    A[openalex_author_dump.py]:::util
classDef util fill:#f6f8fa,stroke:#b3b3b3,color:#333;

Troubleshooting
	•	403 / HTTP error: Set CONTACT_EMAIL to a real, working address; ensure your network allows HTTPS to api.openalex.org.
	•	“No CSV found”: Place a roster CSV in the repo root. Filenames containing Faculty List are preferred.
	•	Missing Name: The matcher will try to synthesize from given/family columns; otherwise add a Name column in “Last, First …” form.
	•	Zero works for some authors: The fetcher writes a single blank work row for that author (to preserve coverage). Check date bounds.
	•	Venue not recognized as FT: Extend the alias map(s) in Step 3 / Step 4 if OpenAlex uses a variant title.
	•	Slow runs / timeouts: Reduce PER_PAGE, increase sleeps, or run per-year date windows.

⸻

FAQ

Q: Do I have to run the FT filter?
A: No. You can feed the full works CSV directly into the pivot script if you want totals across all venues.

Q: Can I change the date window without re-matching?
A: Yes. Matching (Step 1) is independent—re-run only Step 2 (and 3/4 if needed).

Q: Does the pipeline support rosters without “Last, First …”?
A: Yes; scripts will try to derive names from given/family columns. If that fails, add a Name column.

⸻

Contributing

Issues and PRs welcome! Please keep outputs stable (column names/order).
If you add venues or alias mappings, include tests or a small example snippet in the PR.

⸻

License

MIT. See LICENSE.

⸻

Attribution

This project uses the OpenAlex￼ API. Please acknowledge OpenAlex in downstream reports per their guidance.
