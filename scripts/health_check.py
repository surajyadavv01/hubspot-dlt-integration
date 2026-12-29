#!/usr/bin/env python3
"""Check the running service: GET http://localhost:5200/health

Usage: python scripts/health_check.py [base_url]
Exit code 0 = healthy, 1 = unhealthy/unreachable. Also used as the Docker
HEALTHCHECK command.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else os.getenv(
        "SERVICE_BASE_URL", "http://localhost:5200"
    )
    url = f"{base.rstrip('/')}/health"
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        print(f"UNHEALTHY: GET {url} failed: {exc}")
        return 1
    print(json.dumps(payload, indent=2))
    return 0 if payload.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
