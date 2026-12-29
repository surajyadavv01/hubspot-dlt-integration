# Service API Documentation — hubspot_deals (Task 1.4)

REST API exposed by this extraction service (`app.py`). Base URL in
development: `http://localhost:5200` (stage `5201`, prod `5202` — see
`config/hubspot-deals-etl.json`). Interactive index: `GET /docs/`.

## Authentication

- If `SERVICE_API_KEY` is set in the environment, every `/api/*` request
  must send header `X-API-Key: <key>`; otherwise `401` is returned.
- The HubSpot access token is **not** part of this API's auth: it is read
  from the server environment (`HUBSPOT_ACCESS_TOKEN`). For local testing a
  token may optionally be passed per scan request (used in memory only,
  never logged or stored) — environment configuration is preferred.
- `GET /health` and `GET /docs/` are always public.

## Endpoints

### 1. Health check

```http
GET /health
```

```bash
curl http://localhost:5200/health
```

Response `200 OK`:

```json
{
  "status": "ok",
  "service": "hubspot_deals",
  "database": "ok",
  "hubspot_token_configured": false,
  "mock_mode": false,
  "timestamp": "2026-12-29T07:00:00+00:00"
}
```

### 2. API documentation index

```http
GET /docs/
```

Returns an HTML page listing the endpoints and the `docs/` files.

### 3. Start a deal-extraction scan

```http
POST /api/scans
Content-Type: application/json
X-API-Key: <key, if SERVICE_API_KEY is set>
```

Request body (all fields optional):

| Field | Type | Default | Description |
|---|---|---|---|
| `tenant_id` | string | `"default"` | Tenant the deals belong to (`_tenant_id`). |
| `page_size` | integer 1–100 | `100` | HubSpot page size per request. |
| `mock` | boolean | `false` | `true` runs against clearly-labelled SAMPLE deals (offline demo/tests). |
| `hubspot_access_token` | string | — | Optional per-request token for local testing; prefer `HUBSPOT_ACCESS_TOKEN` env var. Never logged/stored. |

Example — live scan (token from server environment):

```bash
curl -X POST http://localhost:5200/api/scans \
  -H "Content-Type: application/json" \
  -d '{"tenant_id": "default", "page_size": 100}'
```

Example — offline mock scan (SAMPLE data, proves the pipeline end-to-end):

```bash
curl -X POST http://localhost:5200/api/scans \
  -H "Content-Type: application/json" \
  -d '{"mock": true, "page_size": 2}'
```

Response `201 Created` (scan runs synchronously; with checkpoint resume if a
previous run was interrupted):

```json
{
  "scan_id": "3f9c1e2a-0000-4000-8000-000000000000",
  "tenant_id": "default",
  "status": "completed",
  "records_extracted": 5,
  "mock": true,
  "error": null,
  "started_at": "2026-12-29T07:00:00+00:00",
  "finished_at": "2026-12-29T07:00:01+00:00"
}
```

### 4. Get scan status/result

```http
GET /api/scans/{scan_id}
```

```bash
curl http://localhost:5200/api/scans/<scan_id>
```

Response `200 OK`: same shape as the scan object above
(`status`: `running` | `completed` | `failed`).
Unknown id → `404 {"error": "Scan not found"}`.

### 5. List extracted deals

```http
GET /api/deals?tenant_id=default&limit=100
```

```bash
curl "http://localhost:5200/api/deals?tenant_id=default&limit=100"
```

Response `200 OK`:

```json
{
  "tenant_id": "default",
  "count": 1,
  "deals": [
    {
      "deal_id": "SAMPLE-DEAL-1",
      "deal_name": "SAMPLE - Starter Package",
      "amount": 5000.0,
      "deal_stage": "qualifiedtobuy",
      "pipeline": "default",
      "deal_type": "newbusiness",
      "close_date": "2027-02-15T00:00:00+00:00",
      "is_closed": false,
      "is_closed_won": false,
      "_extracted_at": "2026-12-29T07:00:00+00:00",
      "_scan_id": "3f9c1e2a-0000-4000-8000-000000000000",
      "_tenant_id": "default",
      "raw_properties": {"dealname": "SAMPLE - Starter Package", "amount": "5000"}
    }
  ]
}
```

(SAMPLE deal shown because this example is from a mock run; live runs return
real HubSpot deal ids and values.)

## Error responses

All errors are JSON: `{"error": "<message>"}`.

| Status | When |
|---|---|
| `400` | Invalid JSON body, invalid `page_size`, or missing HubSpot token for a live scan |
| `401` | `SERVICE_API_KEY` is set and `X-API-Key` is missing/wrong |
| `404` | Unknown path or unknown `scan_id` |
| `502` | HubSpot API error (message includes HubSpot status, e.g. `HubSpot API error 401: ...`) |
| `500` | Unexpected server error |

## Typical workflow

```bash
# 1. Start the service
docker compose up -d --build        # or: python app.py

# 2. Health check
curl http://localhost:5200/health

# 3. Start a scan (live token in .env) and note the scan_id
curl -X POST http://localhost:5200/api/scans \
  -H "Content-Type: application/json" -d '{"page_size": 100}'

# 4. Check the scan result
curl http://localhost:5200/api/scans/<scan_id>

# 5. Verify extracted deals
curl "http://localhost:5200/api/deals?limit=100"

# 6. API docs in the browser
open http://localhost:5200/docs/
```
