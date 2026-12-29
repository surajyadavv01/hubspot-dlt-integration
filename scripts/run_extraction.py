#!/usr/bin/env python3
"""Run one HubSpot deals extraction from the command line.

Usage:
    python scripts/run_extraction.py --mock          # SAMPLE data, offline
    HUBSPOT_ACCESS_TOKEN=pat-... python scripts/run_extraction.py
    python scripts/run_extraction.py --output test-results/extraction-run.json

The real token must come from the environment/.env only. Never commit it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import _load_dotenv  # noqa: E402
from services.extraction_service import ExtractionService, build_hubspot_service  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mock", action="store_true",
                        help="Use clearly-labelled SAMPLE deals instead of HubSpot")
    parser.add_argument("--tenant-id", default="default")
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--db-path", default=os.getenv("SQLITE_DB_PATH", "data/hubspot_deals.db"))
    parser.add_argument("--output", help="Also write the JSON summary to this file")
    args = parser.parse_args()

    _load_dotenv()
    extraction = ExtractionService(db_path=args.db_path)
    service = build_hubspot_service(mock=args.mock)
    scan = extraction.run_scan(
        service, tenant_id=args.tenant_id, page_size=args.page_size, mock=args.mock
    )
    deals = extraction.list_deals(tenant_id=args.tenant_id, limit=1000)
    summary = {
        "data_source": "SAMPLE/MOCK DATA - not real HubSpot records" if args.mock
                       else "HubSpot CRM API v3 (live)",
        "scan": scan,
        "deals_in_store": len(deals),
        "deal_ids": [d["deal_id"] for d in deals],
    }
    print(json.dumps(summary, indent=2))
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=2)
        print(f"Wrote {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
