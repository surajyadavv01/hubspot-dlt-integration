"""Extraction bridge: existing HubSpot services -> Django models.

Reuses services.hubspot_api_service (auth/pagination/retries),
services.mock_hubspot (SAMPLE deals) and services.data_source.transform_deal
so the Django backend and the original DLT service share one pipeline.

Honesty rules:
- mode="mock" stores clearly-labelled SAMPLE deals (source="mock").
- mode="live" needs HUBSPOT_ACCESS_TOKEN in the environment; without it
  we raise instead of pretending a live extraction happened.
"""

import logging
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from services.data_source import transform_deal
from services.hubspot_api_service import HubSpotAPIService
from services.mock_hubspot import MockHubSpotAPIService

from .models import Deal, ExtractionScan

logger = logging.getLogger(__name__)


class LiveTokenMissing(Exception):
    """Raised when a live scan is requested without a HubSpot token."""


def _decimal(value):
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def upsert_deal(record, source, scan):
    """Insert/update one transformed deal row; returns the Deal."""
    close_date = parse_datetime(record["close_date"]) if record.get("close_date") else None
    deal, _created = Deal.objects.update_or_create(
        hubspot_id=str(record["deal_id"]),
        defaults={
            "name": record.get("deal_name") or "(unnamed deal)",
            "amount": _decimal(record.get("amount")),
            "stage": record.get("deal_stage") or "",
            "pipeline": record.get("pipeline") or "default",
            "deal_type": record.get("deal_type") or "",
            "close_date": close_date,
            "description": record.get("description") or "",
            "currency_code": record.get("currency_code") or "USD",
            "is_closed": bool(record.get("is_closed")),
            "is_closed_won": bool(record.get("is_closed_won")),
            "stage_probability": _decimal(record.get("stage_probability")),
            "raw_properties": record.get("raw_properties") or {},
            "source": source,
            "last_scan": scan,
        },
    )
    return deal


def _build_service(mode):
    if mode == ExtractionScan.Mode.MOCK:
        logger.warning("MOCK MODE: extracting SAMPLE deals, not real HubSpot data.")
        return MockHubSpotAPIService()
    token = getattr(settings, "HUBSPOT_ACCESS_TOKEN", "")
    if not token:
        raise LiveTokenMissing(
            "Live extraction needs HUBSPOT_ACCESS_TOKEN in your .env file "
            "(private app 'DLT Deals Extractor', scope crm.objects.deals.read). "
            "Use mode=mock for the offline SAMPLE demo."
        )
    return HubSpotAPIService(
        access_token=token,
        base_url=getattr(settings, "HUBSPOT_BASE_URL", "https://api.hubapi.com"),
    )


def run_extraction(mode="mock", page_size=100):
    """Run one scan synchronously and return the ExtractionScan."""
    scan = ExtractionScan.objects.create(mode=mode)
    source = Deal.Source.MOCK if mode == ExtractionScan.Mode.MOCK else Deal.Source.LIVE
    count = 0
    try:
        service = _build_service(mode)
        for page in service.iter_deal_pages(page_size=page_size):
            for raw_deal in page.get("results", []):
                record = transform_deal(raw_deal, scan_id=str(scan.pk))
                upsert_deal(record, source=source, scan=scan)
                count += 1
        scan.status = ExtractionScan.Status.COMPLETED
    except Exception as exc:  # recorded on the scan, then re-raised
        scan.status = ExtractionScan.Status.FAILED
        scan.error = str(exc)
        scan.records_extracted = count
        scan.finished_at = timezone.now()
        scan.save()
        raise
    scan.records_extracted = count
    scan.finished_at = timezone.now()
    scan.save()
    logger.info("Scan %s (%s) completed: %d deals", scan.pk, mode, count)
    return scan
