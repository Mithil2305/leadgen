# LeadGen Pro 🎯

> Production-grade lead generation — Google Maps & LinkedIn enrichment.
> Extract → Validate → Deduplicate → Enrich → Export.

---

## Folder Structure

```
leadgen/
├── backend/
│   ├── main.py                  # FastAPI app + pipeline orchestrator
│   ├── models.py                # Pydantic models (SearchParams, Lead, JobStatus)
│   ├── scraper/
│   │   ├── google_maps.py       # Google Maps scraper (library + fallback)
│   │   └── linkedin.py          # LinkedIn enricher (API + fallback)
│   ├── processing/
│   │   ├── normalizer.py        # Field standardisation
│   │   ├── validator.py         # Quality checks + async website verification
│   │   ├── deduplicator.py      # Multi-signal deduplication
│   │   └── enricher.py          # Lead scoring + derived fields
│   └── export/
│       └── csv_exporter.py      # CSV generation
├── frontend/
│   └── index.html               # Self-contained dashboard (Tailwind + vanilla JS)
├── exports/                     # Generated CSV files (auto-created)
├── requirements.txt
└── README.md
```

---

## Quick Start

### 1. Install dependencies

```bash
cd leadgen
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. (Optional) Install scraping libraries

For real data (vs. demo data), install at least one:

```bash
# Google Maps
pip install gomaps-py

# LinkedIn (requires credentials)
pip install linkedin-api
```

### 3. (Optional) LinkedIn credentials

Create a `.env` file in the `backend/` directory:

```env
LINKEDIN_USER=your@email.com
LINKEDIN_PASS=yourpassword
```

> ⚠️ LinkedIn scraping may violate their ToS. Use responsibly.

### 4. Run the server

```bash
cd backend
uvicorn main:app --reload --port 8000
```

### 5. Open the dashboard

Navigate to **http://localhost:8000** in your browser.

---

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/scrape` | Start a scraping job |
| GET | `/api/job/{id}/status` | Poll job progress |
| GET | `/api/job/{id}/logs` | Stream pipeline logs |
| GET | `/api/job/{id}/results` | Get leads as JSON |
| GET | `/api/job/{id}/download` | Download CSV |
| GET | `/api/jobs` | List all jobs |
| DELETE | `/api/job/{id}` | Delete a job |

### POST `/api/scrape` — Request body

```json
{
  "query": "digital marketing agency",
  "locations": ["New York, NY", "Los Angeles, CA"],
  "min_rating": 4.0,
  "min_reviews": 10,
  "limit": 100,
  "require_website": true,
  "require_phone": true,
  "require_open": false,
  "enrich_linkedin": true
}
```

---

## CSV Schema

| Column | Type | Description |
|--------|------|-------------|
| `name` | string | Business name |
| `category` | string | Business type/category |
| `rating` | float | Google rating (0–5) |
| `reviews` | int | Number of reviews |
| `lead_score` | float | Composite quality score (0–100) |
| `phone` | string | E.164 formatted phone |
| `phone_valid` | Yes/No | Phone number passed validation |
| `website` | string | Full URL |
| `website_valid` | Yes/No | Website returned HTTP < 400 |
| `email` | string | Inferred contact email |
| `address` | string | Street address |
| `city` | string | City |
| `state` | string | State/region |
| `country` | string | Country |
| `latitude` | float | GPS latitude |
| `longitude` | float | GPS longitude |
| `is_open` | Yes/No/Unknown | Currently open status |
| `hours` | string | Business hours |
| `linkedin_url` | string | LinkedIn company page |
| `linkedin_employees` | string | Employee count from LinkedIn |
| `hiring_signals` | Yes/No | Active job postings detected |
| `description` | string | Business description |
| `source` | string | Data source identifier |
| `scraped_at` | ISO 8601 | Timestamp of extraction |

---

## Architecture

```
User Input (frontend)
      │
      ▼
POST /api/scrape  →  FastAPI BackgroundTask
                          │
                    ┌─────▼──────┐
                    │  SCRAPER   │  GoogleMapsScraper (async, throttled)
                    │            │  LinkedInEnricher (async, semaphored)
                    └─────┬──────┘
                          │
                    ┌─────▼──────┐
                    │ NORMALIZER │  Unicode, phone E.164, URL normalisation
                    └─────┬──────┘
                          │
                    ┌─────▼──────┐
                    │ VALIDATOR  │  Rating/review thresholds, phone check,
                    │            │  async HTTP HEAD website verification
                    └─────┬──────┘
                          │
                    ┌─────▼──────┐
                    │ DEDUPER    │  Phone + domain + name/city fingerprint
                    └─────┬──────┘
                          │
                    ┌─────▼──────┐
                    │  ENRICHER  │  Lead scoring, email inference
                    └─────┬──────┘
                          │
                    ┌─────▼──────┐
                    │  EXPORTER  │  Clean CSV → exports/
                    └────────────┘
```

---

## Performance Notes

- Website validation uses `asyncio.Semaphore(10)` — 10 concurrent HEAD requests
- LinkedIn enrichment uses `asyncio.Semaphore(3)` — throttled to 3 concurrent
- Scraping uses per-location staggered delays (1.2–3.0s) to avoid rate-limits
- All I/O is async (httpx) — no blocking calls in the pipeline
- Jobs run in FastAPI `BackgroundTask` — API remains responsive during scraping
