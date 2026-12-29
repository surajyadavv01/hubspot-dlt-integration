"""Extraction service: runs scans and stores deals (Task 3.3/3.4).

Imports are wired to the HubSpot implementation:

    from services.data_source import deals_resource, hubspot_deals_source
    from services.hubspot_api_service import HubSpotAPIService

Destination strategy:
- If ``dlt`` is installed AND ``DATABASE_URL`` points at PostgreSQL, the DLT
  pipeline loads into the ``hubspot_deals`` dataset (schema name from
  ``DLT_DATASET_NAME``) with merge-on-``deal_id`` semantics.
- Otherwise the built-in fallback writes to a local SQLite database whose
  ``deals`` table mirrors docs/database-schema.md, so the whole flow
  (scan -> transform -> checkpoint -> store -> verify) runs offline.

Every scan is recorded in a ``scans`` table with status and record count so
``GET /api/scans/{scan_id}`` can report progress/results.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from services.data_source import deals_resource, hubspot_deals_source
from services.hubspot_api_service import HubSpotAPIService
from services.mock_hubspot import MockHubSpotAPIService

logger = logging.getLogger(__name__)

DEAL_COLUMNS = [
    "deal_id", "deal_name", "amount", "deal_stage", "pipeline", "deal_type",
    "close_date", "create_date", "last_modified_date", "owner_id",
    "description", "currency_code", "is_closed", "is_closed_won",
    "stage_probability", "forecast_amount", "projected_amount",
    "closed_amount", "tcv", "num_associated_contacts", "archived",
    "raw_properties", "_extracted_at", "_scan_id", "_tenant_id",
]

_CREATE_DEALS_SQL = """
CREATE TABLE IF NOT EXISTS deals (
    deal_id TEXT NOT NULL,
    deal_name TEXT,
    amount REAL,
    deal_stage TEXT,
    pipeline TEXT,
    deal_type TEXT,
    close_date TEXT,
    create_date TEXT,
    last_modified_date TEXT,
    owner_id TEXT,
    description TEXT,
    currency_code TEXT,
    is_closed INTEGER,
    is_closed_won INTEGER,
    stage_probability REAL,
    forecast_amount REAL,
    projected_amount REAL,
    closed_amount REAL,
    tcv REAL,
    num_associated_contacts INTEGER,
    archived INTEGER NOT NULL DEFAULT 0,
    raw_properties TEXT,
    _extracted_at TEXT NOT NULL,
    _scan_id TEXT,
    _tenant_id TEXT NOT NULL DEFAULT 'default',
    PRIMARY KEY (_tenant_id, deal_id)
);
CREATE INDEX IF NOT EXISTS idx_deals_tenant_stage ON deals (_tenant_id, deal_stage);
CREATE INDEX IF NOT EXISTS idx_deals_tenant_close ON deals (_tenant_id, close_date);
CREATE INDEX IF NOT EXISTS idx_deals_scan ON deals (_scan_id);
"""

_CREATE_SCANS_SQL = """
CREATE TABLE IF NOT EXISTS scans (
    scan_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    status TEXT NOT NULL,
    records_extracted INTEGER NOT NULL DEFAULT 0,
    mock INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ExtractionService:
    def __init__(
        self,
        db_path: str = "data/hubspot_deals.db",
        checkpoint_dir: str = "data/checkpoints",
    ):
        self.db_path = db_path
        self.checkpoint_dir = checkpoint_dir
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        os.makedirs(checkpoint_dir, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_CREATE_DEALS_SQL)
        self._conn.executescript(_CREATE_SCANS_SQL)
        self._conn.commit()

    # ------------------------------------------------------------------ scans
    def run_scan(
        self,
        service: Any,
        tenant_id: str = "default",
        page_size: int = 100,
        mock: bool = False,
        resume: bool = True,
    ) -> Dict[str, Any]:
        """Run one extraction scan synchronously and return its summary."""
        scan_id = str(uuid.uuid4())
        self._conn.execute(
            "INSERT INTO scans (scan_id, tenant_id, status, mock, started_at) "
            "VALUES (?, ?, 'running', ?, ?)",
            (scan_id, tenant_id, int(mock), _now()),
        )
        self._conn.commit()
        checkpoint_path = os.path.join(self.checkpoint_dir, f"{tenant_id}.json")
        count = 0
        try:
            for record in deals_resource(
                service,
                tenant_id=tenant_id,
                scan_id=scan_id,
                page_size=page_size,
                checkpoint_path=checkpoint_path,
                resume=resume,
            ):
                self._upsert_deal(record)
                count += 1
            self._conn.commit()
            self._finish_scan(scan_id, "completed", count)
            logger.info("Scan %s completed: %d records", scan_id, count)
        except Exception as exc:  # recorded, then re-raised for the caller
            self._conn.rollback()
            self._finish_scan(scan_id, "failed", count, error=str(exc))
            logger.exception("Scan %s failed after %d records", scan_id, count)
            raise
        return self.get_scan(scan_id)

    def run_dlt_pipeline(
        self,
        service: HubSpotAPIService,
        tenant_id: str = "default",
        page_size: int = 100,
    ) -> Any:
        """Load via real DLT into PostgreSQL (requires dlt + DATABASE_URL)."""
        import dlt  # type: ignore  # optional dependency

        pipeline = dlt.pipeline(
            pipeline_name=os.getenv("DLT_PIPELINE_NAME", "hubspot_deals"),
            destination="postgres",
            dataset_name=os.getenv("DLT_DATASET_NAME", "hubspot_deals"),
        )
        source = hubspot_deals_source(
            service,
            tenant_id=tenant_id,
            page_size=page_size,
            checkpoint_path=os.path.join(self.checkpoint_dir, f"{tenant_id}.json"),
        )
        return pipeline.run(source)

    def _finish_scan(self, scan_id, status, count, error=None):
        self._conn.execute(
            "UPDATE scans SET status=?, records_extracted=?, error=?, finished_at=? "
            "WHERE scan_id=?",
            (status, count, error, _now(), scan_id),
        )
        self._conn.commit()

    def get_scan(self, scan_id: str) -> Optional[Dict[str, Any]]:
        row = self._conn.execute(
            "SELECT * FROM scans WHERE scan_id=?", (scan_id,)
        ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["mock"] = bool(result["mock"])
        return result

    # ------------------------------------------------------------------ deals
    def _upsert_deal(self, record: Dict[str, Any]) -> None:
        values = []
        for column in DEAL_COLUMNS:
            value = record.get(column)
            if column == "raw_properties":
                value = json.dumps(value or {})
            elif isinstance(value, bool):
                value = int(value)
            values.append(value)
        placeholders = ", ".join("?" for _ in DEAL_COLUMNS)
        updates = ", ".join(
            f"{c}=excluded.{c}" for c in DEAL_COLUMNS if c not in ("deal_id", "_tenant_id")
        )
        self._conn.execute(
            f"INSERT INTO deals ({', '.join(DEAL_COLUMNS)}) VALUES ({placeholders}) "
            f"ON CONFLICT (_tenant_id, deal_id) DO UPDATE SET {updates}",
            values,
        )

    def list_deals(self, tenant_id: str = "default", limit: int = 100) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM deals WHERE _tenant_id=? ORDER BY deal_id LIMIT ?",
            (tenant_id, limit),
        ).fetchall()
        deals = []
        for row in rows:
            deal = dict(row)
            deal["raw_properties"] = json.loads(deal.get("raw_properties") or "{}")
            for flag in ("is_closed", "is_closed_won", "archived"):
                if deal.get(flag) is not None:
                    deal[flag] = bool(deal[flag])
            deals.append(deal)
        return deals

    def health(self) -> Dict[str, Any]:
        try:
            self._conn.execute("SELECT 1").fetchone()
            database = "ok"
        except sqlite3.Error as exc:  # pragma: no cover
            database = f"error: {exc}"
        return {
            "status": "ok" if database == "ok" else "degraded",
            "service": "hubspot_deals",
            "database": database,
            "hubspot_token_configured": bool(os.getenv("HUBSPOT_ACCESS_TOKEN")),
            "mock_mode": os.getenv("HUBSPOT_MOCK_MODE", "false").lower() == "true",
            "timestamp": _now(),
        }


def build_hubspot_service(mock: bool = False) -> Any:
    """Create the API service from environment configuration."""
    if mock or os.getenv("HUBSPOT_MOCK_MODE", "false").lower() == "true":
        logger.warning("MOCK MODE: using SAMPLE deals, not real HubSpot data.")
        return MockHubSpotAPIService()
    return HubSpotAPIService(
        access_token=os.getenv("HUBSPOT_ACCESS_TOKEN", ""),
        base_url=os.getenv("HUBSPOT_BASE_URL", "https://api.hubapi.com"),
        timeout=float(os.getenv("HUBSPOT_TIMEOUT_SECONDS", "30")),
        max_retries=int(os.getenv("HUBSPOT_MAX_RETRIES", "3")),
    )
