# Interview Explanation — HubSpot DLT Integration (Hinglish)

Ye file tumhare liye hai Suraj, taaki interview me tum poora project apne
words me confidently explain kar sako. Pehle 30-second wali summary yaad
karo, phir file-by-file flow. English lines bhi di hain jo tum seedha bol
sakte ho.

---

## 30-second summary (English me bolne ke liye)

> "This project is a HubSpot Deals data-extraction service called
> hubspot_deals. It connects to the HubSpot CRM API v3 using a private-app
> access token, fetches deals with cursor-based pagination, handles rate
> limits with retry and backoff, transforms the data into a clean database
> schema with ETL metadata, and loads it using a DLT-style pipeline with
> checkpointing — so if a run stops in between, it resumes from where it
> left off instead of starting again. It also exposes a small REST API with
> a health endpoint, scan endpoints, and documentation at /docs/."

## Poora workflow, step by step

1. **Structure pehle (Phase 1):** Task ke hisaab se pehle service structure
   banaya — project name `hubspot-deals-etl`, service name `hubspot_deals`,
   ports dev 5200 / stage 5201 / prod 5202. Ye sab
   `config/hubspot-deals-etl.json` me hai.
2. **Documentation (Phase 1):** `docs/` folder me teen documents hain —
   HubSpot API integration, database schema design, aur apni service ki
   API documentation. Pehle design clear kiya, phir code likha.
3. **HubSpot setup (Phase 2):** Developer account → test account →
   Private App "DLT Deals Extractor" → scope `crm.objects.deals.read` →
   access token. Token sirf `.env` me rehta hai, Git me kabhi nahi jata.
   Phir 5 test deals banaye jaate hain alag stages aur amounts ke saath
   ($5K qualified, $25K presentation scheduled, $50K, $75K closed won,
   $100K closed lost).
4. **Implementation (Phase 3):** API service deals laati hai, data source
   unhe transform + checkpoint karta hai, extraction service database me
   load karti hai, aur `app.py` HTTP API deta hai.
5. **Testing (Task 3.4):** Docker se service start, `/health` check, scan
   chalao, 5 deals verify karo, checkpoint interrupt/resume test karo,
   `/docs/` kholo.

## File by file — kya hai, kyun hai

### `config/hubspot-deals-etl.json`
DLT Generator wali configuration: project name, service name, teeno ports,
HubSpot source details aur pipeline settings (primary key `deal_id`, merge
mode). Interview line: *"All naming and port configuration lives in one
config file, exactly as the generator expects."*

### `services/hubspot_api_service.py` — HubSpot se baat karne wala
- **Auth:** har request me header `Authorization: Bearer <token>` jata hai.
  Token private app se milta hai, scope sirf deals read ka hai.
- **`get_deals()`:** ek page laata hai —
  `GET /crm/v3/objects/deals?limit=&after=&properties=&archived=`.
  Limit 1–100 validate hoti hai kyunki HubSpot ka max 100 hai.
- **Pagination:** HubSpot cursor-based hai. Response me
  `paging.next.after` milta hai, wahi cursor agli request me `after` ban ke
  jata hai. Jab `paging` nahi aata, matlab data khatam.
- **Rate limiting:** HubSpot ki limit 150 requests / 10 seconds hai. Code me
  sliding-window limiter hai jo limit cross hone se pehle wait karata hai.
  Agar phir bhi 429 aaye, to `Retry-After` header ya exponential backoff
  (1s, 2s, 4s) se retry hota hai. 5xx server errors pe bhi retry hai.
- **Error handling:** 401 (galat token) aur 403 (scope missing) pe retry
  nahi hota, seedha `HubSpotAPIError` raise hota hai status + message ke
  saath. Token kabhi log nahi hota.
- **`validate_credentials()`:** `limit=1` ki chhoti request karke check
  karta hai token kaam kar raha hai ya nahi.
- Transport injectable hai, isliye tests bina internet ke mock responses se
  chalte hain. `requests` ho to wo use hota hai, warna standard library.

Interview line: *"The API service handles authentication, cursor pagination,
rate limiting and retries, so the rest of the pipeline never worries about
HubSpot's limits."*

### `services/data_source.py` — DLT resource + transformation + checkpoint
- **`transform_deal()`:** HubSpot sab values string me deta hai. Ye function
  amount ko number, `"true"/"false"` ko boolean, dates ko ISO-8601 UTC me
  badalta hai, aur har record me ETL metadata jodta hai: `_extracted_at`,
  `_scan_id`, `_tenant_id`. Original properties `raw_properties` JSON me
  bhi save hoti hain taaki kuch lose na ho.
- **`deals_resource()`:** generator hai jo page-by-page deals yield karta
  hai. Har N pages ke baad **checkpoint** file me next cursor save ho jata
  hai. Run beech me ruk jaye to agli baar wahi cursor se resume hota hai,
  page 1 se nahi. Ek page dobara aa bhi jaye to primary key `deal_id` pe
  merge/upsert hota hai, duplicate nahi banta — isko at-least-once
  delivery kehte hain.
- **`hubspot_deals_source()`:** agar `dlt` package installed hai to real DLT
  source banta hai (`@dlt.resource(name="deals", primary_key="deal_id",
  write_disposition="merge")`), warna wahi generator fallback wrapper se
  chalta hai. Matlab project bina heavy dependency ke bhi run/test hota
  hai, aur production me DLT + PostgreSQL use kar sakta hai.

Interview line: *"The data source transforms HubSpot's string properties
into typed columns, adds ETL metadata, and checkpoints the pagination cursor
so extraction can resume after an interruption."*

### `services/extraction_service.py` — scan chalana aur data store karna
- Imports updated hain: `deals_resource` data source se aur
  `HubSpotAPIService` API service se.
- **`run_scan()`:** scan record banata hai (status running → completed/
  failed, kitne records aaye), deals ko database me upsert karta hai.
- Destination do tarike ki hai: DLT installed + PostgreSQL ho to DLT
  pipeline `hubspot_deals` dataset me load karta hai; warna built-in SQLite
  fallback wahi schema use karta hai local verification ke liye.
- **`health()`:** database check, token configured hai ya nahi, mock mode —
  yehi `/health` endpoint deta hai.

### `services/mock_hubspot.py` — SAMPLE data (honesty point)
Isme 5 sample deals hain jinke IDs `SAMPLE-DEAL-1` jaise hain. Ye real
HubSpot data **nahi** hai — sirf offline demo aur tests ke liye hai taaki
poora pipeline bina token ke prove ho jaye. Interview me agar poochha jaye
to saaf bolna: *"Mock mode uses clearly-labelled sample data for offline
testing; live mode uses the real private-app token."* Ye honesty plus point
hai, minus nahi.

### `app.py` — HTTP API
Standard library se bana hai, koi framework dependency nahi:
- `GET /health` — service zinda hai ya nahi
- `GET /docs/` — API documentation page
- `POST /api/scans` — extraction scan start karo
- `GET /api/scans/{id}` — scan ka status/result
- `GET /api/deals` — extracted deals dekho

Agar `SERVICE_API_KEY` set hai to `/api/*` pe `X-API-Key` header chahiye.
HubSpot token environment se aata hai, API se nahi.

### `docs/` — teen documents
- `api-integration.md`: HubSpot endpoint, auth, scopes, query params,
  sample response, rate limits, error table, saari deal properties.
- `database-schema.md`: PostgreSQL `CREATE TABLE`, type mapping, indexes
  (tenant+stage, tenant+close_date, scan_id), multi-tenant design.
- `api-documentation.md`: apni service ke endpoints, request/response
  examples, error codes, poora curl workflow.

### Database design — kyun aisa hai
- Primary key composite hai: `(_tenant_id, deal_id)` — har tenant ka data
  alag, same deal ID do tenants me clash nahi karega.
- Amounts `NUMERIC`, dates `TIMESTAMPTZ`, flags `BOOLEAN` — query karna
  asaan aur sahi.
- `raw_properties JSONB` — HubSpot kal ko naya field de to data lose nahi
  hoga.
- Indexes tenant+stage aur tenant+close_date pe, kyunki funnel aur
  date-range queries wahi se aayengi.

### `Dockerfile` + `docker-compose.yml`
`docker compose up -d --build` se app (port 5200) aur PostgreSQL dono start
hote hain. Dockerfile me non-root user aur `HEALTHCHECK` hai jo
`scripts/health_check.py` chalata hai. Compose me data volumes hain taaki
restart pe data/checkpoint na ude — "service can be stopped and restarted
without issues" wali requirement yahi se poori hoti hai.

### `tests/` — offline tests
12 unit tests, sab mock responses se, internet nahi chahiye: auth header,
pagination, 429 retry, 401 pe no-retry, credential validation,
transformation, checkpoint interrupt-resume, scan storage/upsert, aur HTTP
endpoints. Chalane ke liye: `python -m unittest discover -s tests -v`.

### `test-results/`
Mock run ke results (clearly labelled SAMPLE), health-check output,
database verification, unit-test output, aur `deal-ids.md` jisme tumhe apne
real 5 deal IDs bharne hain HubSpot test account se.

## Agar interviewer ye poochhe to kya bolna hai

**"Checkpointing kaise kaam karta hai?"**
Har page ke baad next cursor ek JSON file me atomically save hota hai
(temp file + rename, taaki crash pe file corrupt na ho). Resume pe wahi
cursor se shuru hota hai. Page repeat ho jaye to primary-key merge duplicate
rok deta hai.

**"Rate limit handle kaise kiya?"**
Do layers: pehle local sliding-window limiter 150/10s ke andar rakhta hai,
phir bhi 429 aaye to Retry-After/backoff se retry. 5xx pe bhi same retry,
lekin 401/403 pe retry nahi — wo config galti hai, wait karne se theek nahi
hogi.

**"Token secure kaise rakha?"**
Sirf `.env` me, `.gitignore` me `.env` excluded, `.env.example` me sirf
placeholder, logs me token kabhi print nahi hota, scope bhi minimum hai —
sirf `crm.objects.deals.read`.

**"DLT kyun, seedha script kyun nahi?"**
DLT schema handling, merge/upsert aur destination loading standardise karta
hai. Maine resource ko DLT-compatible rakha hai lekin fallback bhi diya hai
taaki bina DLT install kiye local run aur tests ho jayein.

**"Multi-tenancy kaise hai?"**
Har row me `_tenant_id`, composite primary key, per-tenant checkpoint files,
aur saari queries tenant-filtered. Production me row-level security ya
per-tenant schema bhi possible hai bina code change ke.

**"Sabse mushkil part kya tha?"**
Cursor pagination ke saath checkpoint resume sahi karna — interrupt ke baad
na data miss ho, na duplicate bane. Isiliye at-least-once + primary-key
merge design chuna, aur iska dedicated test bhi likha hai.

## Ek line me poora project

*"HubSpot se deals securely laana, saaf karke database me daalna, beech me
ruk jaye to wahi se resume karna — yehi is service ka kaam hai."*

## Django backend + Swagger (FINAL BACKEND PROJECT wala hissa)

**30-second English summary:** *"On top of the extraction pipeline I built
a Django backend with Django REST Framework. Deals and extraction scans
are Django models, the API exposes health, deal list/detail, stage-wise
statistics for visualization, and a scan endpoint that triggers mock or
live extraction. drf-spectacular generates the OpenAPI schema and Swagger
UI at /api/docs/ automatically from the serializers and views."*

**Django kyun / structure kya hai?**
`hubspot_backend/` project hai — settings saari environment variables se
aati hain (secret key, debug, allowed hosts, HubSpot token), kuch
hard-code nahi. `deals/` app hai — models, serializers, views, admin,
tests, migrations. Ye Django ki standard best-practice layout hai.

**Models kya hain?**
Do models: `Deal` — HubSpot deal ke fields mirror karta hai (hubspot_id
unique, amount Decimal, stage choices, close_date, raw_properties JSON
taaki original data kabhi lose na ho, source = seed/mock/live taaki pata
chale data kahan se aaya). `ExtractionScan` — har extraction run ka record
(mode, status, kitne records, error, time) audit ke liye.

**API endpoints kaun se hain?**
`GET /api/health/`, `GET /api/deals/` (stage/source filter ke saath),
`GET /api/deals/{hubspot_id}/`, `GET /api/deals/stats/` (stage-wise total
— chart/visualization ke liye ready data), `GET /api/scans/` aur
`POST /api/scans/` extraction trigger karne ke liye.

**Swagger UI kaise kaam karta hai?**
drf-spectacular serializers aur views ko padh ke OpenAPI schema khud bana
deta hai. `/api/docs/` pe Swagger UI khulta hai jahan har endpoint try kar
sakte ho, `/api/schema/` pe raw schema milta hai. Documentation code ke
saath hamesha updated rehti hai, alag se maintain nahi karni padti.

**Mock vs live scan?**
`{"mode": "mock"}` SAMPLE deals store karta hai, clearly labelled — offline
demo ke liye. `{"mode": "live"}` asli HubSpot API call karta hai, uske
liye `.env` me private-app token chahiye; token na ho to API 400 error
deta hai, jhoothi success nahi dikhata. Dono mode wahi purani `services/`
code reuse karte hain — pagination, retry, transform sab same.

**Seed data kya hai?**
`python manage.py seed_test_deals` HubSpot test account ki 5 asli test
deals (real IDs, total $255,000) database me daalta hai. Dobara chalane pe
duplicate nahi banta — hubspot_id pe upsert hota hai.

**Tests?**
10 Django tests (models, seed idempotency, API, stats, mock scan, bina
token live scan reject, Swagger pages) + purane 12 unit tests. Sab pass.
