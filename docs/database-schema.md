# Database Schema Design — HubSpot Deals (Task 1.3)

Target database: **PostgreSQL**, dataset/schema name **`hubspot_deals`**
(the DLT pipeline name and dataset name are both `hubspot_deals`, matching
the service name in `config/hubspot-deals-etl.json`). For local/offline runs
the built-in fallback creates the same logical table in SQLite
(`data/hubspot_deals.db`); column names and semantics are identical.

## 1. Design goals

- One row per HubSpot deal, per tenant (multi-tenant isolation).
- Primary key = HubSpot deal id, so re-runs **merge/upsert** instead of
  duplicating (DLT `write_disposition="merge"`, `primary_key="deal_id"`).
- Typed columns for querying (amounts numeric, dates timestamptz, flags
  boolean) **plus** the untouched HubSpot `properties` JSON, so nothing is
  lost when HubSpot adds fields.
- ETL metadata on every row: `_extracted_at`, `_scan_id`, `_tenant_id`.

## 2. Table: `hubspot_deals.deals`

```sql
CREATE SCHEMA IF NOT EXISTS hubspot_deals;

CREATE TABLE IF NOT EXISTS hubspot_deals.deals (
    -- Identity ------------------------------------------------------------
    deal_id                   TEXT        NOT NULL,  -- HubSpot object id (PK)
    _tenant_id                TEXT        NOT NULL DEFAULT 'default',

    -- Deal attributes (HubSpot property -> column) ------------------------
    deal_name                 TEXT,                  -- dealname
    amount                    NUMERIC(18, 2),        -- amount
    deal_stage                TEXT,                  -- dealstage
    pipeline                  TEXT,                  -- pipeline
    deal_type                 TEXT,                  -- dealtype
    close_date                TIMESTAMPTZ,           -- closedate
    create_date               TIMESTAMPTZ,           -- createdate
    last_modified_date        TIMESTAMPTZ,           -- hs_lastmodifieddate
    owner_id                  TEXT,                  -- hubspot_owner_id
    description               TEXT,                  -- description
    currency_code             TEXT,                  -- deal_currency_code
    is_closed                 BOOLEAN,               -- hs_is_closed
    is_closed_won             BOOLEAN,               -- hs_is_closed_won
    stage_probability         NUMERIC(5, 4),         -- hs_deal_stage_probability
    forecast_amount           NUMERIC(18, 2),        -- hs_forecast_amount
    projected_amount          NUMERIC(18, 2),        -- hs_projected_amount
    closed_amount             NUMERIC(18, 2),        -- hs_closed_amount
    tcv                       NUMERIC(18, 2),        -- hs_tcv
    num_associated_contacts   INTEGER,               -- num_associated_contacts
    archived                  BOOLEAN     NOT NULL DEFAULT FALSE,
    raw_properties            JSONB       NOT NULL DEFAULT '{}'::jsonb,

    -- ETL metadata ---------------------------------------------------------
    _extracted_at             TIMESTAMPTZ NOT NULL,
    _scan_id                  TEXT,

    PRIMARY KEY (_tenant_id, deal_id)
);
```

## 3. Indexes

```sql
-- Stage funnel queries per tenant
CREATE INDEX IF NOT EXISTS idx_deals_tenant_stage
    ON hubspot_deals.deals (_tenant_id, deal_stage);

-- Close-date range queries per tenant
CREATE INDEX IF NOT EXISTS idx_deals_tenant_close_date
    ON hubspot_deals.deals (_tenant_id, close_date);

-- "What did scan X load?" verification queries
CREATE INDEX IF NOT EXISTS idx_deals_scan_id
    ON hubspot_deals.deals (_scan_id);

-- Freshness / incremental checks
CREATE INDEX IF NOT EXISTS idx_deals_last_modified
    ON hubspot_deals.deals (last_modified_date);
```

## 4. HubSpot type → PostgreSQL type mapping

HubSpot returns every property as a string (or null). The transform in
`services/data_source.py` converts before loading:

| HubSpot property type | Example | PostgreSQL type | Conversion |
|---|---|---|---|
| string / enumeration | `dealstage = "closedwon"` | `TEXT` | as-is |
| number (amount) | `amount = "75000"` | `NUMERIC(18,2)` | `float()`; invalid → `NULL` + warning |
| number (probability) | `"0.4"` | `NUMERIC(5,4)` | `float()` |
| datetime | `"2027-02-15T00:00:00Z"` or epoch-ms | `TIMESTAMPTZ` | normalised to ISO-8601 UTC |
| boolean-ish string | `"true"` / `"false"` | `BOOLEAN` | `true/1/yes` → `TRUE` |
| integer count | `"3"` | `INTEGER` | `int()` when all digits |
| whole properties object | `{...}` | `JSONB` | stored verbatim in `raw_properties` |

## 5. Multi-tenant isolation

- Every row carries `_tenant_id`; the primary key is the composite
  `(_tenant_id, deal_id)`, so two tenants can hold the same HubSpot deal id
  without colliding.
- All service queries filter by `_tenant_id` (default tenant: `default`).
- Checkpoints are per tenant (`data/checkpoints/<tenant_id>.json`), so one
  tenant's interrupted scan never blocks another's.
- For stricter isolation in production, enable PostgreSQL row-level
  security on `_tenant_id`, or give each tenant its own schema
  (`hubspot_deals_<tenant>`). The column design supports both without code
  changes.

## 6. Scan bookkeeping table

```sql
CREATE TABLE IF NOT EXISTS hubspot_deals.scans (
    scan_id           TEXT PRIMARY KEY,
    tenant_id         TEXT        NOT NULL,
    status            TEXT        NOT NULL,  -- running | completed | failed
    records_extracted INTEGER     NOT NULL DEFAULT 0,
    mock              BOOLEAN     NOT NULL DEFAULT FALSE,
    error             TEXT,
    started_at        TIMESTAMPTZ NOT NULL,
    finished_at       TIMESTAMPTZ
);
```

## 7. Verification queries

```sql
-- All 5 test deals present?
SELECT deal_id, deal_name, amount, deal_stage, close_date
FROM hubspot_deals.deals
WHERE _tenant_id = 'default'
ORDER BY amount;

-- Count + total pipeline value
SELECT COUNT(*) AS deals, SUM(amount) AS total_amount
FROM hubspot_deals.deals
WHERE _tenant_id = 'default';

-- Latest scan result
SELECT * FROM hubspot_deals.scans ORDER BY started_at DESC LIMIT 1;
```

## 8. Notes / deviations

- DLT normally manages its own load tables and may add `_dlt_load_id` /
  `_dlt_id` columns when loading to PostgreSQL; that is expected and does
  not conflict with this design.
- The SQLite fallback stores `TIMESTAMPTZ` values as ISO-8601 text,
  `BOOLEAN` as 0/1 and `JSONB` as JSON text — same logical schema, local
  verification only.
