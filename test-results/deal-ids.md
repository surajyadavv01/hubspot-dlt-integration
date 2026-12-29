# HubSpot Test Deals — Real IDs (Phase 2, Task 2.2)

Five test deals were created on 29 December 2026 in the HubSpot developer
test account **DLT Integration Test Account** (portal ID `248573113`).
Each deal has a description and a close date.

| # | Deal name | Amount | Stage | Close date | Real HubSpot deal ID |
|---|---|---|---|---|---|
| 1 | DLT-Test-Deal-1-Qualified | $5,000 | Qualified To Buy (`qualifiedtobuy`) | 15 Jan 2027 | `384649253613` |
| 2 | DLT-Test-Deal-2-Presentation-Scheduled | $25,000 | Presentation Scheduled (`presentationscheduled`) | 15 Feb 2027 | `384703459063` |
| 3 | DLT-Test-Deal-3-Decision-Maker-Bought-In | $50,000 | Decision Maker Bought-In (`decisionmakerboughtin`) | 15 Mar 2027 | `384703463147` |
| 4 | DLT-Test-Deal-4-Closed-Won | $75,000 | Closed Won (`closedwon`) | 29 Dec 2026 | `384703454935` |
| 5 | DLT-Test-Deal-5-Closed-Lost | $100,000 | Closed Lost (`closedlost`) | 20 Dec 2026 | `383784799934` |

Descriptions:

1. "Test deal for DLT integration: qualified opportunity worth 5000 dollars."
2. "Test deal for DLT integration: presentation scheduled, worth 25000 dollars."
3. "Test deal for DLT integration: decision maker bought in, worth 50000 dollars."
4. "Test deal for DLT integration: closed won, worth 75000 dollars."
5. "Test deal for DLT integration: closed lost, worth 100000 dollars."

Total amount across the 5 deals: **$255,000**.

## HubSpot account details (no secrets here)

- Developer account ID: `248573098`
- Test account name / portal ID: DLT Integration Test Account / `248573113`
  (shown as expiring 29 Mar 2027)
- Private app name: `DLT Deals Extractor` (app ID `69351729`, under
  Settings → Integrations → Legacy Apps)
- Scopes granted: `crm.objects.deals.read` (only scope)
- Access token: generated and stored in local `.env` only — **never write
  it in this file or commit it to Git.**

## Verification after live extraction

- [x] 5 test deals created in the test account with real IDs above
- [ ] All 5 IDs above appear in `GET /api/deals` output after a live scan
      with the token in `.env`
- [ ] Amounts/stages in the database match this table
- [ ] Live extraction summary saved in `test-results/` (replacing the
      SAMPLE files)
