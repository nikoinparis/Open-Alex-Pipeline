# OpenAlex UCB Faculty Pipeline

> A composable toolkit for matching UC Berkeley faculty to OpenAlex author profiles and analyzing their publication patterns.

## 📋 Overview

This pipeline provides a systematic workflow to:
1. **Match** faculty roster to OpenAlex Authors (restricted to UC Berkeley)
2. **Fetch** each author's works over a specified date range
3. **Filter** to FT Top-50 venues (optional)
4. **Analyze** publication patterns with per-author matrices and journal totals

## 🚀 Quick Start

```bash
# Install dependencies
pip install requests pandas

# Clone the repository
git clone <your-repo-url>
cd openalex-faculty-pipeline

# Configure your email in the scripts
# Edit CONTACT_EMAIL in each script: "your.email@berkeley.edu"

# Run the complete pipeline
python openalex_match_roster.py
python openalex_fetch_works.py
python openalex_publisher_pivot.py
```

## 📁 Repository Structure

```
.
├── openalex_match_roster.py        # Step 1: Match roster to OpenAlex authors
├── openalex_fetch_works.py         # Step 2: Fetch author publications
├── filter_ft50_works_with_dates.py # Step 3: Filter to FT50 venues (optional)
├── openalex_publisher_pivot.py     # Step 4: Create publication matrices
├── openalex_author_dump.py         # Utility: Fetch full author details
├── output/                          # Generated CSV outputs
└── cache/                           # Raw JSONL audit logs
```

## 📊 Workflow

```mermaid
graph LR
    A[Faculty Roster CSV] --> B[1. Match Authors]
    B --> C[2. Fetch Works]
    C --> D[3. Filter FT50<br/>Optional]
    C --> E[4. Pivot Analysis]
    D --> E
    E --> F[Publication Matrices]
```

## 🔧 Detailed Usage

### Step 1: Match Faculty to OpenAlex Authors

```bash
python openalex_match_roster.py
```

**Input:** Faculty roster CSV with `Name` column  
**Output:** 
- `output/openalex_matches.csv` - Successful matches
- `output/openalex_not_found.csv` - Unmatched faculty
- `cache/openalex_candidates.jsonl` - Raw candidate data

**Configuration:**
```python
CONTACT_EMAIL = "your.email@berkeley.edu"  # Required by OpenAlex
PER_PAGE = 25                               # Results per API call
SLEEP_BETWEEN_REQUESTS = 0.20               # Rate limiting
```

### Step 2: Fetch Publications

```bash
python openalex_fetch_works.py
```

**Input:** `output/openalex_matches.csv`  
**Output:** `output/openalex_works_YYYY-MM-DD_to_YYYY-MM-DD.csv`

**Configuration:**
```python
FROM_DATE = "2022-01-01"      # Start date (inclusive)
TO_DATE = None                 # End date (None = today)
```

**Output Columns:**
1. Author's family name
2. Authors given name
3. Authors full name
4. article title
5. article publish year
6. article publish month
7. journal name
8. journal volume
9. journal issue
10. work doi
11. is open access

### Step 3: Filter to FT50 Venues (Optional)

```bash
python filter_ft50_works_with_dates.py
```

Filters publications to Financial Times Top-50 journals within a specific date window.

**Configuration:**
```python
FROM_YEAR, FROM_MONTH = 2022, 1
TO_YEAR, TO_MONTH = 2025, 11
```

### Step 4: Generate Publication Analysis

```bash
python openalex_publisher_pivot.py
```

**Outputs:**
- `output/ft_author_journal_matrix.csv` - Per-author publication counts
- `output/ft_journal_totals.csv` - Aggregate journal statistics

## 📈 Data Contracts

### Author Matrix Columns
- Author Family Name
- Authors Given Name  
- Authors Full Name
- Open Alex ID
- The Amount of Works
- [One column per FT50 journal]
- [One column per FT11 recommendation journal]

### Journal Totals Format
| category | journal_name | total_count |
|----------|-------------|-------------|
| FT50 | Journal of Finance | 42 |
| FT11-extra | Academy of Management Annals | 15 |
| Other | Nature Communications | 8 |

## 🔬 Utility Scripts

### Fetch Complete Author Record

```bash
python openalex_author_dump.py A5086990639
# Or run interactively:
python openalex_author_dump.py
```

Outputs full JSON record to `author_A5086990639.json`

## ⚙️ Configuration Reference

| Script | Key Parameters |
|--------|---------------|
| `openalex_match_roster.py` | `CONTACT_EMAIL`, `PER_PAGE`, `SLEEP_BETWEEN_REQUESTS` |
| `openalex_fetch_works.py` | `CONTACT_EMAIL`, `FROM_DATE`, `TO_DATE` |
| `filter_ft50_works_with_dates.py` | Date ranges, FT50 journal list |
| `openalex_publisher_pivot.py` | Input file paths, journal categorization |

## 🐛 Troubleshooting

### Common Issues

| Problem | Solution |
|---------|----------|
| **403 / HTTP Error** | Set `CONTACT_EMAIL` to a valid address |
| **No CSV found** | Ensure roster CSV is in project root with "Faculty List" in filename |
| **Zero works for author** | Check date ranges; some authors may have no publications in period |
| **Venue not recognized as FT** | Add journal name variants to alias map in scripts |
| **Slow performance** | Reduce `PER_PAGE`, increase sleep times |

### Network Requirements
- HTTPS access to `api.openalex.org`
- Valid email for OpenAlex authentication

## 📝 Requirements

- Python 3.9+
- Required packages:
  ```
  requests
  pandas
  ```

## 📚 Data Sources

This project uses the [OpenAlex](https://openalex.org/) API for academic publication data. Please acknowledge OpenAlex in any reports or publications using this data.

## 🤝 Contributing

Contributions are welcome! Please ensure:
- Column names and order remain stable
- Include tests for new features
- Document any new configuration options

## 📄 License

MIT License - see [LICENSE](LICENSE) file for details

## 🙏 Acknowledgments

- [OpenAlex](https://openalex.org/) for providing open academic metadata
- UC Berkeley Haas School of Business

---

**Questions?** Please open an issue in the repository.
