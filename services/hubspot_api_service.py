"""HubSpot CRM API v3 client for the Deals object.

Responsibilities (Task 3.2 of the HubSpot DLT Integration Test):
- authenticate with a HubSpot private-app access token (Bearer header),
- fetch deals with cursor-based pagination (``paging.next.after``),
- respect HubSpot rate limits (150 requests / 10 seconds) with a local
  sliding-window limiter plus retry/backoff on HTTP 429 and 5xx,
- raise a typed :class:`HubSpotAPIError` for API errors,
- validate credentials and log every request/response summary.

The HTTP transport is injectable so unit tests run fully offline with mocked
HubSpot responses. By default ``requests`` is used when installed, otherwise
the standard-library ``urllib`` transport is used, so the service runs with
zero third-party dependencies.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from typing import Any, Callable, Deque, Dict, Iterable, Iterator, List, Optional

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.hubapi.com"
DEALS_PATH = "/crm/v3/objects/deals"

#: Deal properties requested from HubSpot by default. These map 1:1 to the
#: columns documented in docs/database-schema.md.
DEFAULT_DEAL_PROPERTIES: List[str] = [
    "dealname",
    "amount",
    "dealstage",
    "pipeline",
    "dealtype",
    "closedate",
    "createdate",
    "hs_lastmodifieddate",
    "hubspot_owner_id",
    "description",
    "deal_currency_code",
    "hs_is_closed",
    "hs_is_closed_won",
    "hs_deal_stage_probability",
    "hs_forecast_amount",
    "hs_projected_amount",
    "hs_closed_amount",
    "hs_tcv",
    "num_associated_contacts",
]


class HubSpotAPIError(Exception):
    """Raised when HubSpot returns a non-success HTTP status."""

    def __init__(self, status_code: int, message: str, category: Optional[str] = None):
        super().__init__(f"HubSpot API error {status_code}: {message}")
        self.status_code = status_code
        self.message = message
        self.category = category


class _UrllibResponse:
    """Minimal response object matching the shape the service expects."""

    def __init__(self, status_code: int, headers: Dict[str, str], body: bytes):
        self.status_code = status_code
        self.headers = headers
        self._body = body
        self.text = body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.text) if self.text else {}


def _urllib_transport(method, url, headers, params, timeout):
    """Standard-library HTTP transport (fallback when requests is absent)."""
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return _UrllibResponse(resp.status, dict(resp.headers), resp.read())
    except urllib.error.HTTPError as exc:  # 4xx/5xx still carry a JSON body
        return _UrllibResponse(exc.code, dict(exc.headers or {}), exc.read())


def _default_transport():
    try:
        import requests  # type: ignore

        def _requests_transport(method, url, headers, params, timeout):
            return requests.request(
                method, url, headers=headers, params=params, timeout=timeout
            )

        return _requests_transport
    except ImportError:  # pragma: no cover - exercised only without requests
        return _urllib_transport


class RateLimiter:
    """Sliding-window limiter: at most ``max_requests`` per ``window_seconds``.

    HubSpot's burst limit for private apps is 150 requests / 10 seconds, so
    those are the defaults. ``clock``/``sleeper`` are injectable for tests.
    """

    def __init__(
        self,
        max_requests: int = 150,
        window_seconds: float = 10.0,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock
        self._sleeper = sleeper
        self._timestamps: Deque[float] = deque()

    def acquire(self) -> None:
        now = self._clock()
        while self._timestamps and now - self._timestamps[0] >= self.window_seconds:
            self._timestamps.popleft()
        if len(self._timestamps) >= self.max_requests:
            wait = self.window_seconds - (now - self._timestamps[0])
            if wait > 0:
                logger.warning("Local rate limit reached; waiting %.2fs", wait)
                self._sleeper(wait)
                now = self._clock()
                while (
                    self._timestamps
                    and now - self._timestamps[0] >= self.window_seconds
                ):
                    self._timestamps.popleft()
        self._timestamps.append(self._clock())


class HubSpotAPIService:
    """Client for HubSpot CRM v3 Deals endpoints."""

    def __init__(
        self,
        access_token: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        max_retries: int = 3,
        transport: Optional[Callable[..., Any]] = None,
        sleeper: Callable[[float], None] = time.sleep,
        rate_limiter: Optional[RateLimiter] = None,
    ):
        if not access_token:
            raise ValueError(
                "HubSpot access token is required. Set HUBSPOT_ACCESS_TOKEN "
                "in your .env file (never commit the real token)."
            )
        self.access_token = access_token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self._transport = transport or _default_transport()
        self._sleeper = sleeper
        self._rate_limiter = rate_limiter or RateLimiter(sleeper=sleeper)

    # ------------------------------------------------------------------ auth
    def _headers(self) -> Dict[str, str]:
        """Authentication: private-app access token as a Bearer header."""
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    # ------------------------------------------------------------- transport
    def _request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None):
        url = f"{self.base_url}{path}"
        attempt = 0
        while True:
            self._rate_limiter.acquire()
            logger.info("HubSpot %s %s params=%s", method, path, params)
            response = self._transport(
                method, url, self._headers(), params or {}, self.timeout
            )
            status = response.status_code
            if 200 <= status < 300:
                return response.json()
            message, category = self._parse_error(response)
            retryable = status == 429 or status >= 500
            if retryable and attempt < self.max_retries:
                delay = self._retry_delay(response, attempt)
                logger.warning(
                    "HubSpot %s %s -> %s (%s); retry %d/%d in %.1fs",
                    method, path, status, message, attempt + 1, self.max_retries, delay,
                )
                self._sleeper(delay)
                attempt += 1
                continue
            logger.error("HubSpot %s %s failed: %s %s", method, path, status, message)
            raise HubSpotAPIError(status, message, category)

    @staticmethod
    def _parse_error(response) -> tuple:
        try:
            body = response.json()
            return (
                body.get("message") or getattr(response, "text", "") or "Unknown error",
                body.get("category"),
            )
        except Exception:
            return (getattr(response, "text", "") or "Unknown error", None)

    @staticmethod
    def _retry_delay(response, attempt: int) -> float:
        """Honour Retry-After when present, else exponential backoff (cap 30s)."""
        headers = getattr(response, "headers", {}) or {}
        retry_after = headers.get("Retry-After") or headers.get("retry-after")
        if retry_after is not None:
            try:
                return max(0.0, float(retry_after))
            except (TypeError, ValueError):
                pass
        return min(30.0, float(2**attempt))

    # ----------------------------------------------------------------- deals
    def get_deals(
        self,
        limit: int = 100,
        after: Optional[str] = None,
        properties: Optional[Iterable[str]] = None,
        archived: bool = False,
    ) -> Dict[str, Any]:
        """Fetch one page of deals.

        GET /crm/v3/objects/deals?limit=&after=&properties=&archived=
        Returns the raw HubSpot payload: {"results": [...], "paging": {...}}.
        """
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100 (HubSpot maximum).")
        params: Dict[str, Any] = {
            "limit": limit,
            "properties": ",".join(properties or DEFAULT_DEAL_PROPERTIES),
            "archived": str(archived).lower(),
        }
        if after:
            params["after"] = after
        payload = self._request("GET", DEALS_PATH, params)
        logger.info("Fetched %d deals (after=%s)", len(payload.get("results", [])), after)
        return payload

    def iter_deal_pages(
        self,
        page_size: int = 100,
        start_after: Optional[str] = None,
        properties: Optional[Iterable[str]] = None,
        max_pages: Optional[int] = None,
    ) -> Iterator[Dict[str, Any]]:
        """Yield raw deal pages, following HubSpot's cursor pagination."""
        after = start_after
        seen_cursors = set()
        pages = 0
        while True:
            payload = self.get_deals(limit=page_size, after=after, properties=properties)
            pages += 1
            yield payload
            paging = payload.get("paging") or {}
            next_cursor = (paging.get("next") or {}).get("after")
            if not next_cursor:
                return
            if next_cursor in seen_cursors:  # defensive: avoid infinite loop
                logger.warning("Repeated pagination cursor %s; stopping.", next_cursor)
                return
            if max_pages is not None and pages >= max_pages:
                return
            seen_cursors.add(next_cursor)
            after = str(next_cursor)

    def get_all_deals(
        self,
        page_size: int = 100,
        properties: Optional[Iterable[str]] = None,
    ) -> Iterator[Dict[str, Any]]:
        """Yield every deal (raw HubSpot object) across all pages."""
        for page in self.iter_deal_pages(page_size=page_size, properties=properties):
            yield from page.get("results", [])

    # -------------------------------------------------------------- utilities
    def validate_credentials(self) -> bool:
        """Return True if the token works, False on 401/403.

        Any other error (network, 5xx after retries) is raised so callers do
        not mistake an outage for bad credentials.
        """
        try:
            self.get_deals(limit=1)
            logger.info("HubSpot credentials validated successfully.")
            return True
        except HubSpotAPIError as exc:
            if exc.status_code in (401, 403):
                logger.error("HubSpot credential validation failed: %s", exc.message)
                return False
            raise
