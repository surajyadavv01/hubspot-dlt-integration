# HubSpot Test Deals — IDs to Record (Phase 2, Task 2.2)

Create these 5 deals in your HubSpot **test account**, then replace each
`REPLACE-WITH-REAL-DEAL-ID` placeholder with the real deal ID from HubSpot.
Do not invent IDs — the verification step checks that exactly these IDs come
back from the extraction.

| # | Deal name (suggested) | Amount | Stage | Close date | Real HubSpot deal ID |
|---|---|---|---|---|---|
| 1 | Starter Package | $5,000 | Qualified to buy (`qualifiedtobuy`) | _set a future date_ | `REPLACE-WITH-REAL-DEAL-ID-1` |
| 2 | Growth Package | $25,000 | Presentation scheduled (`presentationscheduled`) | _set a future date_ | `REPLACE-WITH-REAL-DEAL-ID-2` |
| 3 | Business Package | $50,000 | Decision maker bought in (`decisionmakerboughtin`) | _set a future date_ | `REPLACE-WITH-REAL-DEAL-ID-3` |
| 4 | Enterprise Package | $75,000 | Closed won (`closedwon`) | _set a past date_ | `REPLACE-WITH-REAL-DEAL-ID-4` |
| 5 | Premium Package | $100,000 | Closed lost (`closedlost`) | _set a past date_ | `REPLACE-WITH-REAL-DEAL-ID-5` |

For each deal also add:

- a meaningful **description**,
- deal type (`newbusiness` / `existingbusiness`) — mix them for variety,
- a **close date** as above.

## How to find the deal ID

Open the deal in HubSpot; the ID is the number in the URL
(`.../record/0-3/<DEAL_ID>`) and is also returned as `id` by
`GET /crm/v3/objects/deals`.

## HubSpot account details (fill in — no secrets here)

- Developer account email: `REPLACE-WITH-YOUR-EMAIL`
- Test account name / portal ID: `REPLACE-WITH-TEST-ACCOUNT`
- Private app name: `DLT Deals Extractor`
- Scopes granted: `crm.objects.deals.read`
- Access token: stored in local `.env` only — **never write it in this file
  or commit it to Git.**

## Verification after live extraction

- [ ] All 5 IDs above appear in `GET /api/deals` output
- [ ] Amounts/stages in the database match this table
- [ ] Live extraction summary saved in `test-results/` (replacing the
      SAMPLE files)
