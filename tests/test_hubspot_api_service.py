"""Offline unit tests for HubSpotAPIService (mocked HubSpot responses)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.hubspot_api_service import (  # noqa: E402
    HubSpotAPIError,
    HubSpotAPIService,
    RateLimiter,
)


class FakeResponse:
    def __init__(self, status_code, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.headers = headers or {}
        self.text = str(self._payload)

    def json(self):
        return self._payload


class FakeTransport:
    """Records requests and replays queued responses."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, params, timeout):
        self.calls.append(
            {"method": method, "url": url, "headers": headers, "params": params}
        )
        return self.responses.pop(0)


def make_service(responses, **kwargs):
    transport = FakeTransport(responses)
    service = HubSpotAPIService(
        access_token="pat-test-token",
        transport=transport,
        sleeper=lambda _s: None,
        rate_limiter=RateLimiter(max_requests=1000, sleeper=lambda _s: None),
        **kwargs,
    )
    return service, transport


class TestHubSpotAPIService(unittest.TestCase):
    def test_auth_header_and_query_params(self):
        service, transport = make_service(
            [FakeResponse(200, {"results": [{"id": "1", "properties": {}}]})]
        )
        payload = service.get_deals(limit=5)
        self.assertEqual(payload["results"][0]["id"], "1")
        call = transport.calls[0]
        self.assertEqual(call["headers"]["Authorization"], "Bearer pat-test-token")
        self.assertTrue(call["url"].endswith("/crm/v3/objects/deals"))
        self.assertEqual(call["params"]["limit"], 5)
        self.assertIn("dealname", call["params"]["properties"])
        self.assertEqual(call["params"]["archived"], "false")

    def test_cursor_pagination_across_pages(self):
        page1 = {
            "results": [{"id": "1", "properties": {}}, {"id": "2", "properties": {}}],
            "paging": {"next": {"after": "cursor-2"}},
        }
        page2 = {"results": [{"id": "3", "properties": {}}]}
        service, transport = make_service([FakeResponse(200, page1), FakeResponse(200, page2)])
        deals = list(service.get_all_deals(page_size=2))
        self.assertEqual([d["id"] for d in deals], ["1", "2", "3"])
        self.assertEqual(transport.calls[1]["params"]["after"], "cursor-2")

    def test_rate_limit_429_retries_with_retry_after(self):
        sleeps = []
        transport = FakeTransport(
            [
                FakeResponse(429, {"message": "rate limited"}, {"Retry-After": "2"}),
                FakeResponse(200, {"results": []}),
            ]
        )
        service = HubSpotAPIService(
            access_token="pat-test-token",
            transport=transport,
            sleeper=sleeps.append,
            rate_limiter=RateLimiter(max_requests=1000, sleeper=lambda _s: None),
        )
        self.assertEqual(service.get_deals(limit=1)["results"], [])
        self.assertEqual(sleeps, [2.0])
        self.assertEqual(len(transport.calls), 2)

    def test_server_error_retries_then_succeeds(self):
        service, transport = make_service(
            [FakeResponse(503, {"message": "unavailable"}), FakeResponse(200, {"results": []})]
        )
        self.assertEqual(service.get_deals(limit=1)["results"], [])
        self.assertEqual(len(transport.calls), 2)

    def test_unauthorized_raises_without_retry(self):
        service, transport = make_service(
            [FakeResponse(401, {"message": "bad token", "category": "INVALID_AUTHENTICATION"})]
        )
        with self.assertRaises(HubSpotAPIError) as ctx:
            service.get_deals(limit=1)
        self.assertEqual(ctx.exception.status_code, 401)
        self.assertEqual(len(transport.calls), 1)

    def test_validate_credentials(self):
        service, _ = make_service([FakeResponse(200, {"results": []})])
        self.assertTrue(service.validate_credentials())
        service, _ = make_service([FakeResponse(403, {"message": "missing scope"})])
        self.assertFalse(service.validate_credentials())

    def test_limit_validation_and_missing_token(self):
        service, _ = make_service([])
        with self.assertRaises(ValueError):
            service.get_deals(limit=101)
        with self.assertRaises(ValueError):
            HubSpotAPIService(access_token="")


if __name__ == "__main__":
    unittest.main()
