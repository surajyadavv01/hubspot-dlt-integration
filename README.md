# hubspot-deals-etl — HubSpot Deals DLT Extraction Service

A working HubSpot Deals data-extraction service built for the **HubSpot DLT
Integration Test**: it validates the DLT Generator workflow by generating the
service structure, documenting the integration, and implementing a complete
extract → transform → checkpoint → load pipeline for HubSpot CRM Deals.

- **Project name:** `hubspot-deals-etl`
- **Service name:** `hubspot_deals`
- **Ports:** dev `5200`, stage `5201`, prod `5202`
  (see `config/hubspot-deals-etl.json`)

> **Status:** the code, docs, Docker setup and offline tests are complete
> and verified. On 29 December 2026 the HubSpot developer account, test
> account (portal `248573113`), private app "DLT Deals Extractor" (scope
> `crm.objects.deals.read` only) and 5 real test deals were created; the
> real deal IDs are recorded in `test-results/deal-ids.md`. The results in
> `test-results/` marked SAMPLE/MOCK still come from built-in sample data —
> to replace them, put the private-app token in `.env`, run a live scan,
> and save the live summary. Never commit the token.

## Architecture

```
HubSpot CRM API v3                 This service                     Destination
GET /crm/v3/objects/deals
        │
        ▼
services/hubspot_api_service.py    Bearer-token auth, cursor pagination,
                                   150 req/10s limiter, 429/5xx retry+backoff
        │
        ▼
services/data_source.py            DLT resource "deals" (primary_key=deal_id,
                                   merge), type transformation, ETL metadata,
                                   cursor checkpointing every N pages
        │
        ▼
services/extraction_service.py     Scan bookkeeping + loading
        ├── DLT pipeline ────────► PostgreSQL (dataset: hubspot_deals)
        └── built-in fallback ───► SQLite (data/hubspot_deals.db)
app.py                             HTTP API: /health, /docs/, /api/scans, /api/deals
```

If the `dlt` package is installed and `DATABASE_URL` points at PostgreSQL,
loading uses a real DLT pipeline. Otherwise the zero-dependency fallback
runs the identical transform/checkpoint logic into SQLite, so the project
works and tests offline. The HTTP service uses only the Python standard
library.

## Repository layout

```
hubspot-dlt-integration/
├── app.py                          # HTTP service (health/docs/scans/deals)
├── config/
│   └── hubspot-deals-etl.json      # project/service names + ports (Task 1.1)
├── services/
│   ├── hubspot_api_service.py      # HubSpot API client (Task 3.2)
│   ├── data_source.py              # DLT deals resource + checkpointing (Task 3.3)
│   ├── extraction_service.py       # scan runner + storage (imports updated)
│   └── mock_hubspot.py             # clearly-labelled SAMPLE deals (offline)
├── docs/
│   ├── api-integration.md          # HubSpot API integration (Task 1.2)
│   ├── database-schema.md          # PostgreSQL schema design (Task 1.3)
│   └── api-documentation.md        # this service's REST API (Task 1.4)
├── scripts/
│   ├── run_extraction.py           # CLI extraction runner
│   └── health_check.py             # GET /health checker (Docker HEALTHCHECK)
├── tests/                          # offline unit tests (mocked HubSpot)
├── test-results/                   # mock results + placeholders for real IDs
├── Dockerfile
├── docker-compose.yml              # app + PostgreSQL
├── .env.example                    # configuration template (no secrets)
├── requirements.txt                # zero required dependencies
├── requirements-dlt.txt            # optional: real DLT + PostgreSQL loading
└── INTERVIEW_EXPLANATION.md        # simple Hinglish walkthrough of the project
```

## Setup

### Option A — Docker (recommended, Task 3.4)

```bash
cp .env.example .env        # then edit .env: set HUBSPOT_ACCESS_TOKEN
docker compose up -d --build
curl http://localhost:5200/health
```

### Option B — Local Python (3.10+, no installs needed)

```bash
cp .env.example .env        # then edit .env: set HUBSPOT_ACCESS_TOKEN
python app.py               # listens on PORT (default 5200)
curl http://localhost:5200/health
```

### Optional — real DLT loading into PostgreSQL

```bash
pip install -r requirements-dlt.txt
# set DATABASE_URL=postgresql://user:password@localhost:5432/hubspot in .env
```

## HubSpot account setup (Phase 2 — do this in your own account)

1. Go to <https://developers.hubspot.com/> and create a free developer
   account.
2. Create a **test account** in the developer portal.
3. **Settings → Integrations → Private Apps** → create **"DLT Deals
   Extractor"** with scope **`crm.objects.deals.read`**.
4. Copy the access token into `.env` as `HUBSPOT_ACCESS_TOKEN`
   (never commit `.env`).
5. Create **5 test deals** with variety, e.g.:

   | Deal | Amount | Stage |
   |---|---|---|
   | Starter Package | $5,000 | Qualified to buy |
   | Growth Package | $25,000 | Presentation scheduled |
   | Business Package | $50,000 | Decision maker bought in |
   | Enterprise Package | $75,000 | Closed won |
   | Premium Package | $100,000 | Closed lost |

   Add descriptions and close dates, then note each deal ID in
   `test-results/deal-ids.md`.

## Run an extraction

```bash
# Offline proof with SAMPLE data (no token needed):
python scripts/run_extraction.py --mock

# Live extraction with your token from .env:
python scripts/run_extraction.py --output test-results/extraction-run.json

# Or via the HTTP API:
curl -X POST http://localhost:5200/api/scans \
  -H "Content-Type: application/json" -d '{"page_size": 100}'
curl "http://localhost:5200/api/deals?limit=100"
```

Checkpointing: the next HubSpot cursor is saved to
`data/checkpoints/<tenant_id>.json` after every page. Interrupt a run and
start it again — it resumes from the saved cursor. Re-loading the same deal
upserts on `(_tenant_id, deal_id)`, so duplicates cannot accumulate.

## Tests

```bash
python -m unittest discover -s tests -v
```

All tests run offline with mocked HubSpot responses: auth header, cursor
pagination, 429/5xx retry with backoff, credential validation,
transformation/type conversion, checkpoint interrupt-and-resume, scan
storage/upsert, and the HTTP `/health`, `/docs/`, `/api/scans`, `/api/deals`
endpoints.

## Configuration

See `.env.example` for every variable (HubSpot token/base URL/timeout/
retries, `PORT`, `SERVICE_API_KEY`, `DATABASE_URL`, DLT pipeline/dataset
names, checkpoint and SQLite paths). All secrets live in `.env` only;
`.env.example` contains placeholders, and `.gitignore` excludes `.env`.

## Documentation

- `docs/api-integration.md` — HubSpot CRM v3 deals endpoint, auth, scopes,
  pagination, rate limits, errors, property list.
- `docs/database-schema.md` — PostgreSQL `hubspot_deals.deals` design,
  type mapping, indexes, multi-tenancy, verification queries.
- `docs/api-documentation.md` — this service's REST endpoints with
  request/response examples.
- `INTERVIEW_EXPLANATION.md` — file-by-file Hinglish explanation to prepare
  for explaining the project in interview.
