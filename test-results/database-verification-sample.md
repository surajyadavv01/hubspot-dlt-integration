# Database Verification — SAMPLE/MOCK Run

> **SAMPLE/MOCK DATA:** this verification is against the built-in sample
> deals (`SAMPLE-DEAL-*`) loaded into the local SQLite fallback store.
> It proves the transform/load/verify flow; it is **not** real HubSpot
> data. Repeat the same queries after the live extraction (PostgreSQL
> versions are in `docs/database-schema.md`).

## Query: deals ordered by amount

```sql
SELECT deal_id, deal_name, amount, deal_stage, close_date, _tenant_id, _scan_id
FROM deals ORDER BY amount;
```

| deal_id | deal_name | amount | deal_stage | close_date | _tenant_id |
|---|---|---:|---|---|---|
| SAMPLE-DEAL-1 | SAMPLE - Starter Package | 5000 | qualifiedtobuy | 2027-02-15T00:00:00+00:00 | default |
| SAMPLE-DEAL-2 | SAMPLE - Growth Package | 25000 | presentationscheduled | 2027-02-28T00:00:00+00:00 | default |
| SAMPLE-DEAL-3 | SAMPLE - Business Package | 50000 | decisionmakerboughtin | 2027-03-15T00:00:00+00:00 | default |
| SAMPLE-DEAL-4 | SAMPLE - Enterprise Package | 75000 | closedwon | 2026-12-20T00:00:00+00:00 | default |
| SAMPLE-DEAL-5 | SAMPLE - Premium Package | 100000 | closedlost | 2026-12-22T00:00:00+00:00 | default |

## Query: count + total pipeline value

```sql
SELECT COUNT(*) AS deals, SUM(amount) AS total_amount
FROM deals WHERE _tenant_id = 'default';
```

Result: **5 deals, total amount 255000** (5000 + 25000 + 50000 + 75000 + 100000 = 255000, as expected for the sample set).

## Latest scan

- scan_id: `db52da75-5054-4ae0-841d-eece34266d95`
- status: `completed`
- records_extracted: 5
- mock: True (true = SAMPLE data, not live HubSpot)

## Checks

- [x] 5/5 sample deals present with correct amounts and stages
- [x] ETL metadata present (`_extracted_at`, `_scan_id`, `_tenant_id`)
- [x] Re-running the scan upserts on `(_tenant_id, deal_id)` — still 5 rows
- [ ] Same verification against the 5 real HubSpot test deals (after Phase 2)
