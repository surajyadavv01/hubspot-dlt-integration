"""HTTP entry point for the hubspot_deals extraction service.

Endpoints (documented in docs/api-documentation.md):
    GET  /health            -> service health check
    GET  /docs/             -> API documentation index (HTML)
    POST /api/scans         -> start a deal-extraction scan
    GET  /api/scans/{id}    -> scan status/result
    GET  /api/deals         -> extracted deals (local store)

Implemented with the Python standard library only, so
``docker compose up -d --build`` and ``python app.py`` work with no
third-party installs. Port comes from ``PORT`` (dev=5200, stage=5201,
prod=5202, as configured in config/hubspot-deals-etl.json).

Auth: if ``SERVICE_API_KEY`` is set, /api/* requests must send it as the
``X-API-Key`` header. The HubSpot token is read from the environment
(``HUBSPOT_ACCESS_TOKEN``) and is never logged or stored.
"""

from __future__ import annotations

import json
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from services.extraction_service import ExtractionService, build_hubspot_service
from services.hubspot_api_service import HubSpotAPIError, HubSpotAPIService

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("hubspot_deals")

DOCS_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>hubspot_deals API documentation</title></head>
<body>
<h1>hubspot_deals &mdash; API documentation</h1>
<p>HubSpot Deals extraction service. Full documentation lives in the
repository under <code>docs/</code>:</p>
<ul>
  <li><code>docs/api-integration.md</code> &mdash; HubSpot CRM API v3 integration</li>
  <li><code>docs/database-schema.md</code> &mdash; PostgreSQL schema design</li>
  <li><code>docs/api-documentation.md</code> &mdash; this service's REST API</li>
</ul>
<h2>Endpoints</h2>
<ul>
  <li><code>GET /health</code></li>
  <li><code>GET /docs/</code></li>
  <li><code>POST /api/scans</code> &mdash; body: {"tenant_id": "default", "page_size": 100, "mock": false}</li>
  <li><code>GET /api/scans/{scan_id}</code></li>
  <li><code>GET /api/deals?tenant_id=default&amp;limit=100</code></li>
</ul>
</body></html>
"""


def _load_dotenv(path: str = ".env") -> None:
    """Tiny .env loader (no dependency); real environment wins."""
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class HubSpotDealsHandler(BaseHTTPRequestHandler):
    extraction: ExtractionService  # injected by create_server

    # -------------------------------------------------------------- helpers
    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8")) if raw else {}

    def _authorized(self) -> bool:
        expected = os.getenv("SERVICE_API_KEY")
        if not expected:
            return True
        return self.headers.get("X-API-Key") == expected

    def log_message(self, fmt, *args):  # route through logging, not stderr
        logger.info("%s - %s", self.address_string(), fmt % args)

    # ------------------------------------------------------------------ GET
    def do_GET(self):  # noqa: N802 (stdlib naming)
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        try:
            if path == "/health":
                self._send_json(200, self.extraction.health())
            elif path in ("/docs", "/"):
                body = DOCS_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif path == "/api/deals":
                if not self._authorized():
                    return self._send_json(401, {"error": "Invalid or missing X-API-Key"})
                tenant = (query.get("tenant_id") or ["default"])[0]
                limit = int((query.get("limit") or ["100"])[0])
                deals = self.extraction.list_deals(tenant_id=tenant, limit=limit)
                self._send_json(200, {"tenant_id": tenant, "count": len(deals), "deals": deals})
            elif path.startswith("/api/scans/"):
                if not self._authorized():
                    return self._send_json(401, {"error": "Invalid or missing X-API-Key"})
                scan = self.extraction.get_scan(path.rsplit("/", 1)[-1])
                if scan is None:
                    self._send_json(404, {"error": "Scan not found"})
                else:
                    self._send_json(200, scan)
            else:
                self._send_json(404, {"error": f"Not found: {path}"})
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("GET %s failed", path)
            self._send_json(500, {"error": str(exc)})

    # ----------------------------------------------------------------- POST
    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path != "/api/scans":
            return self._send_json(404, {"error": f"Not found: {path}"})
        if not self._authorized():
            return self._send_json(401, {"error": "Invalid or missing X-API-Key"})
        try:
            body = self._read_json_body()
        except (ValueError, UnicodeDecodeError):
            return self._send_json(400, {"error": "Request body must be valid JSON"})
        tenant_id = str(body.get("tenant_id") or "default")
        page_size = int(body.get("page_size") or 100)
        mock = bool(body.get("mock", False))
        # Token normally comes from the environment. A token may also be
        # supplied per-request for testing; it is used in-memory only and
        # never logged or persisted.
        token = body.get("hubspot_access_token")
        try:
            if token and not mock:
                service = HubSpotAPIService(
                    access_token=str(token),
                    base_url=os.getenv("HUBSPOT_BASE_URL", "https://api.hubapi.com"),
                    timeout=float(os.getenv("HUBSPOT_TIMEOUT_SECONDS", "30")),
                )
            else:
                service = build_hubspot_service(mock=mock)
            scan = self.extraction.run_scan(
                service, tenant_id=tenant_id, page_size=page_size, mock=mock
            )
            self._send_json(201, scan)
        except HubSpotAPIError as exc:
            self._send_json(
                502,
                {"error": f"HubSpot API error {exc.status_code}: {exc.message}"},
            )
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("POST /api/scans failed")
            self._send_json(500, {"error": str(exc)})


def create_server(
    host: str = "0.0.0.0",
    port: int = 5200,
    extraction: Optional[ExtractionService] = None,
) -> Tuple[ThreadingHTTPServer, ExtractionService]:
    extraction = extraction or ExtractionService(
        db_path=os.getenv("SQLITE_DB_PATH", "data/hubspot_deals.db"),
        checkpoint_dir=os.getenv("CHECKPOINT_DIR", "data/checkpoints"),
    )
    handler = type("BoundHandler", (HubSpotDealsHandler,), {"extraction": extraction})
    return ThreadingHTTPServer((host, port), handler), extraction


def main() -> None:
    _load_dotenv()
    port = int(os.getenv("PORT", "5200"))
    server, _ = create_server(port=port)
    logger.info("hubspot_deals listening on http://0.0.0.0:%d (health: /health)", port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Shutting down.")
        server.shutdown()


if __name__ == "__main__":
    main()
