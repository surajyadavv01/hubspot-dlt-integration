# Test Results

> **Important — read first:** every result in this folder that says
> **SAMPLE / MOCK** was produced offline with the built-in sample deals in
> `services/mock_hubspot.py`. It proves the pipeline works end-to-end, but
> it is **not** real HubSpot data and no real extraction is claimed.
>
> To complete the real Phase 2 / Task 3.4 verification:
>
> 1. Create the HubSpot developer account + test account.
> 2. Create the private app **"DLT Deals Extractor"** (scope
>    `crm.objects.deals.read`) and put its token in `.env` as
>    `HUBSPOT_ACCESS_TOKEN` (never commit it).
> 3. Create the 5 test deals (see `deal-ids.md`) and fill in their real IDs.
> 4. Run `docker compose up -d --build`, check
>    `curl http://localhost:5200/health`, then start a live scan:
>    `curl -X POST http://localhost:5200/api/scans -H "Content-Type: application/json" -d '{"page_size": 100}'`
> 5. Save the live outputs here (replace the SAMPLE files) and verify all
>    5 deal IDs appear via `GET /api/deals` / the database queries in
>    `docs/database-schema.md`.

## Files

| File | What it shows | Real or sample? |
|---|---|---|
| `deal-ids.md` | The 5 test deals to create + placeholders for their real HubSpot IDs | **Placeholders — fill in** |
| `mock-extraction-results.json` | Full offline extraction run summary (5 SAMPLE deals) | SAMPLE / MOCK |
| `health-check-sample.json` | `GET /health` response from a local run | Real local run, no HubSpot call |
| `database-verification-sample.md` | Database contents after the mock extraction | SAMPLE / MOCK data |
| `unit-test-results.txt` | `python -m unittest discover -s tests -v` output | Real (offline, mocked HubSpot) |

## Deliverables checklist status

### Phase 1 — Documentation
- [x] Service structure generated to DLT Generator layout
      (`config/hubspot-deals-etl.json`: project `hubspot-deals-etl`,
      service `hubspot_deals`, ports 5200/5201/5202)
- [x] `docs/api-integration.md` — HubSpot CRM v3 deals integration
- [x] `docs/database-schema.md` — PostgreSQL schema design
- [x] `docs/api-documentation.md` — service REST API documentation

### Phase 2 — Data setup (needs your HubSpot account)
- [ ] HubSpot developer account + test account created
- [ ] Private app "DLT Deals Extractor" created, scope
      `crm.objects.deals.read`, token stored in `.env` only
- [ ] 5 test deals created; real IDs recorded in `deal-ids.md`

### Phase 3 — Implementation
- [x] `.env.example` environment configuration (placeholders, no secrets)
- [x] `services/hubspot_api_service.py` — auth, pagination, rate limiting,
      error handling, credential validation, logging
- [x] `services/data_source.py` — DLT deals resource, checkpointing,
      transformation, ETL metadata
- [x] Extraction service imports updated (`services/extraction_service.py`)
- [x] Health check endpoint `GET /health` (+ `scripts/health_check.py`)
- [x] API documentation accessible at `GET /docs/`
- [x] Docker services defined (`Dockerfile`, `docker-compose.yml`) with
      healthcheck — verify with `docker compose up -d --build` on a machine
      with Docker
- [ ] Live extraction of the 5 real test deals proven (after Phase 2)
- [ ] Database verification against real deals (after Phase 2)

### Repository quality
- [x] Clear `README.md` with setup instructions
- [x] Sensitive credentials only via `.env` / `.env.example` placeholders
- [x] Test results and logs in `test-results/` (SAMPLE-labelled)
- [x] Code commented and formatted; offline unit tests included
