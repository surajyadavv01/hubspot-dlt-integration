"""DLT-style data source for HubSpot deals (Task 3.3).

Pipeline shape:

    HubSpot CRM API v3  ->  HubSpotAPIService (auth/pagination/retries)
                        ->  deals_resource()  (transform + checkpointing)
                        ->  destination       (DLT -> PostgreSQL, or the
                                               built-in SQLite/JSON fallback)

If the ``dlt`` package is installed, :func:`hubspot_deals_source` returns a
real DLT source whose ``deals`` resource uses ``deal_id`` as primary key and
``merge`` write disposition (so re-runs upsert instead of duplicating). If
``dlt`` is not installed, the same generator is exposed through a small
fallback wrapper so the project still runs and tests offline with zero
third-party dependencies.

Checkpointing: after every ``checkpoint_every_pages`` pages the next
HubSpot cursor is written to a JSON checkpoint file. If a run is
interrupted, the next run resumes from that cursor instead of page 1.
Delivery is at-least-once (a page may be re-read after a crash); the
``deal_id`` primary key + merge/upsert makes that safe.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, Optional

from services.hubspot_api_service import HubSpotAPIService

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------
# Transformation: HubSpot deal object -> flat database row
# --------------------------------------------------------------------------
def _parse_amount(value: Any) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        logger.warning("Could not parse amount %r; storing NULL", value)
        return None


def _parse_bool(value: Any) -> Optional[bool]:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "1", "yes")


def _parse_datetime(value: Any) -> Optional[str]:
    """Normalise HubSpot dates (ISO-8601 or epoch-ms) to ISO-8601 UTC."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
        try:
            ts = int(value) / 1000.0  # HubSpot epoch values are milliseconds
            return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
        except (ValueError, OverflowError, OSError):
            return None
    text = str(value).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        logger.warning("Could not parse datetime %r; storing raw value", value)
        return str(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def transform_deal(
    raw_deal: Dict[str, Any],
    tenant_id: str = "default",
    scan_id: Optional[str] = None,
    extracted_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Flatten one HubSpot deal into the schema in docs/database-schema.md."""
    props = raw_deal.get("properties") or {}
    return {
        # Primary key (HubSpot object id, kept as text).
        "deal_id": str(raw_deal.get("id")),
        "deal_name": props.get("dealname"),
        "amount": _parse_amount(props.get("amount")),
        "deal_stage": props.get("dealstage"),
        "pipeline": props.get("pipeline"),
        "deal_type": props.get("dealtype"),
        "close_date": _parse_datetime(props.get("closedate")),
        "create_date": _parse_datetime(props.get("createdate") or raw_deal.get("createdAt")),
        "last_modified_date": _parse_datetime(
            props.get("hs_lastmodifieddate") or raw_deal.get("updatedAt")
        ),
        "owner_id": props.get("hubspot_owner_id"),
        "description": props.get("description"),
        "currency_code": props.get("deal_currency_code"),
        "is_closed": _parse_bool(props.get("hs_is_closed")),
        "is_closed_won": _parse_bool(props.get("hs_is_closed_won")),
        "stage_probability": _parse_amount(props.get("hs_deal_stage_probability")),
        "forecast_amount": _parse_amount(props.get("hs_forecast_amount")),
        "projected_amount": _parse_amount(props.get("hs_projected_amount")),
        "closed_amount": _parse_amount(props.get("hs_closed_amount")),
        "tcv": _parse_amount(props.get("hs_tcv")),
        "num_associated_contacts": (
            int(props["num_associated_contacts"])
            if str(props.get("num_associated_contacts") or "").isdigit()
            else None
        ),
        "archived": bool(raw_deal.get("archived", False)),
        # Full original properties, so nothing from HubSpot is ever lost.
        "raw_properties": props,
        # ETL metadata required by the task.
        "_extracted_at": extracted_at or datetime.now(timezone.utc).isoformat(),
        "_scan_id": scan_id,
        "_tenant_id": tenant_id,
    }


# --------------------------------------------------------------------------
# Checkpointing
# --------------------------------------------------------------------------
class CheckpointStore:
    """JSON-file checkpoint: {after, pages_completed, records_extracted, ...}."""

    def __init__(self, path: str):
        self.path = path

    def load(self) -> Optional[Dict[str, Any]]:
        if not os.path.exists(self.path):
            return None
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Ignoring unreadable checkpoint %s: %s", self.path, exc)
            return None

    def save(self, state: Dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        state = dict(state, updated_at=datetime.now(timezone.utc).isoformat())
        tmp_path = f"{self.path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2)
        os.replace(tmp_path, self.path)  # atomic: a crash never corrupts it
        logger.info(
            "Checkpoint saved: pages=%s records=%s next_cursor=%s",
            state.get("pages_completed"), state.get("records_extracted"), state.get("after"),
        )

    def clear(self) -> None:
        if os.path.exists(self.path):
            os.remove(self.path)


# --------------------------------------------------------------------------
# The deals resource (generator). Works with or without dlt installed.
# --------------------------------------------------------------------------
def deals_resource(
    service: HubSpotAPIService,
    tenant_id: str = "default",
    scan_id: Optional[str] = None,
    page_size: int = 100,
    checkpoint_path: Optional[str] = None,
    checkpoint_every_pages: int = 1,
    resume: bool = True,
    max_pages: Optional[int] = None,
) -> Iterator[Dict[str, Any]]:
    """Yield transformed deals page by page, checkpointing the cursor.

    Resume behaviour: if an incomplete checkpoint exists and ``resume`` is
    True, extraction continues from the saved cursor. A completed checkpoint
    is ignored (a fresh full extraction starts).
    """
    scan_id = scan_id or str(uuid.uuid4())
    store = CheckpointStore(checkpoint_path) if checkpoint_path else None
    start_after: Optional[str] = None
    pages_completed = 0
    records_extracted = 0

    if store and resume:
        state = store.load()
        if state and not state.get("completed") and state.get("after"):
            start_after = str(state["after"])
            pages_completed = int(state.get("pages_completed") or 0)
            records_extracted = int(state.get("records_extracted") or 0)
            logger.info(
                "Resuming extraction from checkpoint cursor=%s (pages=%d, records=%d)",
                start_after, pages_completed, records_extracted,
            )

    pages_this_run = 0
    for page in service.iter_deal_pages(
        page_size=page_size, start_after=start_after, max_pages=max_pages
    ):
        results = page.get("results", [])
        for raw_deal in results:
            yield transform_deal(raw_deal, tenant_id=tenant_id, scan_id=scan_id)
            records_extracted += 1
        pages_completed += 1
        pages_this_run += 1
        next_cursor = ((page.get("paging") or {}).get("next") or {}).get("after")
        if store and pages_this_run % max(1, checkpoint_every_pages) == 0:
            store.save(
                {
                    "scan_id": scan_id,
                    "tenant_id": tenant_id,
                    "after": str(next_cursor) if next_cursor else None,
                    "pages_completed": pages_completed,
                    "records_extracted": records_extracted,
                    "completed": next_cursor is None,
                }
            )
        if not next_cursor:
            break

    if store:
        store.save(
            {
                "scan_id": scan_id,
                "tenant_id": tenant_id,
                "after": None,
                "pages_completed": pages_completed,
                "records_extracted": records_extracted,
                "completed": True,
            }
        )
    logger.info(
        "Extraction finished: %d records in %d pages (scan_id=%s)",
        records_extracted, pages_completed, scan_id,
    )


class _FallbackSource:
    """DLT-shaped source used when the dlt package is not installed."""

    name = "hubspot_deals"

    def __init__(self, service: HubSpotAPIService, **kwargs: Any):
        self._service = service
        self._kwargs = kwargs

    def deals(self) -> Iterator[Dict[str, Any]]:
        """The deals resource: primary key deal_id, merge/upsert semantics."""
        return deals_resource(self._service, **self._kwargs)


def hubspot_deals_source(service: HubSpotAPIService, **kwargs: Any):
    """Return a DLT source if dlt is installed, else the fallback wrapper.

    With dlt installed the resource is declared as::

        @dlt.resource(name="deals", primary_key="deal_id",
                      write_disposition="merge")
    """
    try:
        import dlt  # type: ignore
    except ImportError:
        logger.info("dlt not installed; using built-in fallback source.")
        return _FallbackSource(service, **kwargs)

    @dlt.resource(name="deals", primary_key="deal_id", write_disposition="merge")
    def deals():
        yield from deals_resource(service, **kwargs)

    @dlt.source(name="hubspot_deals")
    def _source():
        return deals()

    return _source()
