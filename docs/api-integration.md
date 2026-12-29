# HubSpot Deals API Integration (Task 1.2)

This document describes how the `hubspot_deals` service integrates with the
HubSpot CRM API v3 to extract Deals. Implementation:
`services/hubspot_api_service.py`.

## 1. Overview

| Item | Value |
|---|---|
| API | HubSpot CRM API v3 |
| Base URL | `https://api.hubapi.com` (configurable via `HUBSPOT_BASE_URL`) |
| Object | Deals |
| Endpoint | `GET /crm/v3/objects/deals` |
| Auth | Private-app access token, `Authorization: Bearer <token>` |
| Required scope | `crm.objects.deals.read` |
| Pagination | Cursor-based (`paging.next.after` → `after` query parameter) |
| Rate limit | 150 requests / 10 seconds (private apps, burst limit) |

## 2. Authentication — private-app access tokens

1. Create a free developer account at <https://developers.hubspot.com/>.
2. Create a **test account** inside the developer portal.
3. In the test account go to **Settings → Integrations → Private Apps**.
4. Create a private app named **"DLT Deals Extractor"**.
5. Add the scope **`crm.objects.deals.read`**.
6. Generate the access token and store it **only** in your local `.env`
   file as `HUBSPOT_ACCESS_TOKEN`. Never commit it to Git.

Every request sends:

```http
Authorization: Bearer pat-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
Content-Type: application/json
Accept: application/json
```

Credential validation: `HubSpotAPIService.validate_credentials()` performs
`GET /crm/v3/objects/deals?limit=1` and returns `True` on success, `False`
on HTTP 401/403 (bad token / missing scope).

## 3. Deals endpoint

```http
GET https://api.hubapi.com/crm/v3/objects/deals
```

### Query parameters

| Parameter | Type | Required | Description |
|---|---|---|---|
| `limit` | integer (1–100) | No (default 100 in this service) | Page size. HubSpot maximum is 100. |
| `after` | string | No | Pagination cursor from the previous response's `paging.next.after`. |
| `properties` | comma-separated string | No | Deal properties to return. This service requests the list in §5 by default. |
| `archived` | boolean (`true`/`false`) | No (default `false`) | Return archived deals instead of active ones. |
| `propertiesWithHistory` | comma-separated string | No | Properties with full change history (not used by this service). |
| `associations` | comma-separated string | No | Associated object types to include (not used by this service). |

### Example request

```bash
curl "https://api.hubapi.com/crm/v3/objects/deals?limit=5&properties=dealname,amount,dealstage,closedate&archived=false" \
  -H "Authorization: Bearer $HUBSPOT_ACCESS_TOKEN"
```

### Example response (illustrative sample — not real account data)

```json
{
  "results": [
    {
      "id": "12345678901",
      "properties": {
        "dealname": "Example Deal",
        "amount": "5000",
        "dealstage": "qualifiedtobuy",
        "pipeline": "default",
        "dealtype": "newbusiness",
        "closedate": "2027-02-15T00:00:00Z",
        "createdate": "2026-12-29T10:00:00Z",
        "hs_lastmodifieddate": "2026-12-29T10:00:00Z",
        "hubspot_owner_id": null,
        "description": "Example only",
        "deal_currency_code": "USD",
        "hs_is_closed": "false",
        "hs_is_closed_won": "false",
        "hs_deal_stage_probability": "0.2"
      },
      "createdAt": "2026-12-29T10:00:00Z",
      "updatedAt": "2026-12-29T10:00:00Z",
      "archived": false
    }
  ],
  "paging": {
    "next": {
      "after": "12345678901",
      "link": "https://api.hubapi.com/crm/v3/objects/deals?after=12345678901"
    }
  }
}
```

Notes:

- All property values come back as **strings** (or `null`); the data source
  converts amounts/probabilities to numbers, booleans to `true/false`, and
  dates to ISO-8601 UTC (see `services/data_source.py::transform_deal`).
- `paging` is absent on the last page — that is the stop condition.
- The `after` cursor is opaque; never construct it yourself.

## 4. Pagination strategy

`HubSpotAPIService.iter_deal_pages()` follows the cursor until `paging.next`
disappears, guarding against a repeated cursor. `get_all_deals()` flattens
pages into individual deals. The data source checkpoints the cursor after
every N pages so an interrupted extraction resumes instead of restarting
(see `services/data_source.py`).

## 5. Deal properties requested

Default properties (`DEFAULT_DEAL_PROPERTIES` in
`services/hubspot_api_service.py`):

| Property | Meaning | Database column |
|---|---|---|
| `dealname` | Deal name | `deal_name` |
| `amount` | Deal amount | `amount` |
| `dealstage` | Pipeline stage (e.g. `qualifiedtobuy`, `presentationscheduled`, `closedwon`, `closedlost`) | `deal_stage` |
| `pipeline` | Pipeline id (usually `default`) | `pipeline` |
| `dealtype` | `newbusiness` / `existingbusiness` | `deal_type` |
| `closedate` | Expected/actual close date | `close_date` |
| `createdate` | Creation timestamp | `create_date` |
| `hs_lastmodifieddate` | Last modification timestamp | `last_modified_date` |
| `hubspot_owner_id` | Owner id | `owner_id` |
| `description` | Deal description | `description` |
| `deal_currency_code` | Currency (e.g. `USD`) | `currency_code` |
| `hs_is_closed` | Deal is closed | `is_closed` |
| `hs_is_closed_won` | Deal closed as won | `is_closed_won` |
| `hs_deal_stage_probability` | Win probability 0–1 | `stage_probability` |
| `hs_forecast_amount` | Forecast amount | `forecast_amount` |
| `hs_projected_amount` | Projected amount | `projected_amount` |
| `hs_closed_amount` | Closed amount | `closed_amount` |
| `hs_tcv` | Total contract value | `tcv` |
| `num_associated_contacts` | Associated contact count | `num_associated_contacts` |

The complete original `properties` object is also stored as JSON
(`raw_properties`) so no HubSpot data is lost. To discover every property
available in an account, call
`GET /crm/v3/properties/deals` (requires the same read scope family).

Common default-pipeline stages: `appointmentscheduled`, `qualifiedtobuy`,
`presentationscheduled`, `decisionmakerboughtin`, `contractsent`,
`closedwon`, `closedlost`.

## 6. Rate limits

- Private apps: **150 requests per 10 seconds** (burst), plus a daily cap
  depending on the account tier.
- This service enforces the burst limit locally with a sliding-window
  limiter (`RateLimiter`, 150/10s) before every request.
- On HTTP **429**, the service waits for the `Retry-After` header when
  present, otherwise exponential backoff (1s, 2s, 4s, capped at 30s), up to
  `HUBSPOT_MAX_RETRIES` (default 3).

## 7. Error handling

Errors raise `HubSpotAPIError(status_code, message, category)`; HubSpot's
JSON error body (`message`, `category`, `correlationId`) is parsed and
logged. The token is never logged.

| Status | Meaning | Service behaviour |
|---|---|---|
| 200 | Success | Return payload |
| 400 | Bad request (invalid property/parameter) | Raise immediately |
| 401 | Invalid/expired token | Raise immediately; `validate_credentials()` → `False` |
| 403 | Missing scope (`crm.objects.deals.read`) | Raise immediately; `validate_credentials()` → `False` |
| 404 | Object/endpoint not found | Raise immediately |
| 429 | Rate limit exceeded | Retry with `Retry-After`/backoff |
| 5xx | HubSpot server error | Retry with exponential backoff |

## 8. Configuration

| Environment variable | Default | Purpose |
|---|---|---|
| `HUBSPOT_ACCESS_TOKEN` | — (required for live runs) | Private-app token (secret) |
| `HUBSPOT_BASE_URL` | `https://api.hubapi.com` | API base URL |
| `HUBSPOT_TIMEOUT_SECONDS` | `30` | Per-request timeout |
| `HUBSPOT_MAX_RETRIES` | `3` | Retries on 429/5xx |
| `HUBSPOT_MOCK_MODE` | `false` | `true` = use labelled SAMPLE deals offline |
