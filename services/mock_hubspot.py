"""Clearly-labelled SAMPLE HubSpot data for offline demos and tests.

These five deals mirror the variety the task asks Suraj to create in his own
HubSpot test account (stages: qualified / presentation scheduled / closed
won / closed lost; amounts $5K/$25K/$50K/$75K/$100K), but they are NOT real
HubSpot records: every id starts with ``SAMPLE-`` and no real extraction is
claimed anywhere. Replace them by running against a real private-app token.
"""

from __future__ import annotations

from typing import Any, Dict, Iterator, List, Optional

SAMPLE_DEALS: List[Dict[str, Any]] = [
    {
        "id": "SAMPLE-DEAL-1",
        "properties": {
            "dealname": "SAMPLE - Starter Package",
            "amount": "5000",
            "dealstage": "qualifiedtobuy",
            "pipeline": "default",
            "dealtype": "newbusiness",
            "closedate": "2027-02-15T00:00:00Z",
            "createdate": "2026-12-29T10:00:00Z",
            "hs_lastmodifieddate": "2026-12-29T10:00:00Z",
            "description": "SAMPLE deal (mock data, not from HubSpot).",
            "deal_currency_code": "USD",
            "hs_is_closed": "false",
            "hs_is_closed_won": "false",
            "hs_deal_stage_probability": "0.2",
        },
        "createdAt": "2026-12-29T10:00:00Z",
        "updatedAt": "2026-12-29T10:00:00Z",
        "archived": False,
    },
    {
        "id": "SAMPLE-DEAL-2",
        "properties": {
            "dealname": "SAMPLE - Growth Package",
            "amount": "25000",
            "dealstage": "presentationscheduled",
            "pipeline": "default",
            "dealtype": "newbusiness",
            "closedate": "2027-02-28T00:00:00Z",
            "createdate": "2026-12-29T10:05:00Z",
            "hs_lastmodifieddate": "2026-12-29T10:05:00Z",
            "description": "SAMPLE deal (mock data, not from HubSpot).",
            "deal_currency_code": "USD",
            "hs_is_closed": "false",
            "hs_is_closed_won": "false",
            "hs_deal_stage_probability": "0.4",
        },
        "createdAt": "2026-12-29T10:05:00Z",
        "updatedAt": "2026-12-29T10:05:00Z",
        "archived": False,
    },
    {
        "id": "SAMPLE-DEAL-3",
        "properties": {
            "dealname": "SAMPLE - Business Package",
            "amount": "50000",
            "dealstage": "decisionmakerboughtin",
            "pipeline": "default",
            "dealtype": "existingbusiness",
            "closedate": "2027-03-15T00:00:00Z",
            "createdate": "2026-12-29T10:10:00Z",
            "hs_lastmodifieddate": "2026-12-29T10:10:00Z",
            "description": "SAMPLE deal (mock data, not from HubSpot).",
            "deal_currency_code": "USD",
            "hs_is_closed": "false",
            "hs_is_closed_won": "false",
            "hs_deal_stage_probability": "0.6",
        },
        "createdAt": "2026-12-29T10:10:00Z",
        "updatedAt": "2026-12-29T10:10:00Z",
        "archived": False,
    },
    {
        "id": "SAMPLE-DEAL-4",
        "properties": {
            "dealname": "SAMPLE - Enterprise Package",
            "amount": "75000",
            "dealstage": "closedwon",
            "pipeline": "default",
            "dealtype": "newbusiness",
            "closedate": "2026-12-20T00:00:00Z",
            "createdate": "2026-12-01T10:00:00Z",
            "hs_lastmodifieddate": "2026-12-20T10:00:00Z",
            "description": "SAMPLE deal (mock data, not from HubSpot).",
            "deal_currency_code": "USD",
            "hs_is_closed": "true",
            "hs_is_closed_won": "true",
            "hs_deal_stage_probability": "1.0",
        },
        "createdAt": "2026-12-01T10:00:00Z",
        "updatedAt": "2026-12-20T10:00:00Z",
        "archived": False,
    },
    {
        "id": "SAMPLE-DEAL-5",
        "properties": {
            "dealname": "SAMPLE - Premium Package",
            "amount": "100000",
            "dealstage": "closedlost",
            "pipeline": "default",
            "dealtype": "newbusiness",
            "closedate": "2026-12-22T00:00:00Z",
            "createdate": "2026-12-02T10:00:00Z",
            "hs_lastmodifieddate": "2026-12-22T10:00:00Z",
            "description": "SAMPLE deal (mock data, not from HubSpot).",
            "deal_currency_code": "USD",
            "hs_is_closed": "true",
            "hs_is_closed_won": "false",
            "hs_deal_stage_probability": "0.0",
        },
        "createdAt": "2026-12-02T10:00:00Z",
        "updatedAt": "2026-12-22T10:00:00Z",
        "archived": False,
    },
]


class MockHubSpotAPIService:
    """Drop-in replacement for HubSpotAPIService returning SAMPLE deals.

    Implements the same interface the data source uses
    (``iter_deal_pages``/``get_deals``/``validate_credentials``) with real
    cursor pagination over the sample list, so checkpointing and transforms
    are exercised exactly as with the live API.
    """

    def __init__(self, deals: Optional[List[Dict[str, Any]]] = None):
        self._deals = deals if deals is not None else SAMPLE_DEALS

    def get_deals(self, limit: int = 100, after: Optional[str] = None, **_kwargs):
        start = int(after) if after else 0
        page = self._deals[start : start + limit]
        payload: Dict[str, Any] = {"results": page}
        next_index = start + limit
        if next_index < len(self._deals):
            payload["paging"] = {"next": {"after": str(next_index)}}
        return payload

    def iter_deal_pages(
        self,
        page_size: int = 100,
        start_after: Optional[str] = None,
        properties=None,
        max_pages: Optional[int] = None,
    ) -> Iterator[Dict[str, Any]]:
        after = start_after
        pages = 0
        while True:
            payload = self.get_deals(limit=page_size, after=after)
            pages += 1
            yield payload
            next_cursor = ((payload.get("paging") or {}).get("next") or {}).get("after")
            if not next_cursor or (max_pages is not None and pages >= max_pages):
                return
            after = str(next_cursor)

    def validate_credentials(self) -> bool:
        return True
