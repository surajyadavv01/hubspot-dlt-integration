"""Seed the 5 real HubSpot test-account deals into the Django database.

These deals were created on 29 December 2026 in the HubSpot developer
test account "DLT Integration Test Account" (portal 248573113); the real
IDs are recorded in test-results/deal-ids.md. They are test-account
deals, not customer data. Safe to re-run (upserts on hubspot_id).

Usage: python manage.py seed_test_deals
"""

from datetime import datetime, timezone
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone as dj_timezone

from deals.models import Deal, ExtractionScan

TEST_DEALS = [
    {
        "hubspot_id": "384649253613",
        "name": "DLT-Test-Deal-1-Qualified",
        "amount": Decimal("5000"),
        "stage": Deal.Stage.QUALIFIED_TO_BUY,
        "close_date": datetime(2027, 1, 15, tzinfo=timezone.utc),
        "description": "Test deal for DLT integration: qualified opportunity worth 5000 dollars.",
        "is_closed": False,
        "is_closed_won": False,
    },
    {
        "hubspot_id": "384703459063",
        "name": "DLT-Test-Deal-2-Presentation-Scheduled",
        "amount": Decimal("25000"),
        "stage": Deal.Stage.PRESENTATION_SCHEDULED,
        "close_date": datetime(2027, 2, 15, tzinfo=timezone.utc),
        "description": "Test deal for DLT integration: presentation scheduled, worth 25000 dollars.",
        "is_closed": False,
        "is_closed_won": False,
    },
    {
        "hubspot_id": "384703463147",
        "name": "DLT-Test-Deal-3-Decision-Maker-Bought-In",
        "amount": Decimal("50000"),
        "stage": Deal.Stage.DECISION_MAKER_BOUGHT_IN,
        "close_date": datetime(2027, 3, 15, tzinfo=timezone.utc),
        "description": "Test deal for DLT integration: decision maker bought in, worth 50000 dollars.",
        "is_closed": False,
        "is_closed_won": False,
    },
    {
        "hubspot_id": "384703454935",
        "name": "DLT-Test-Deal-4-Closed-Won",
        "amount": Decimal("75000"),
        "stage": Deal.Stage.CLOSED_WON,
        "close_date": datetime(2026, 12, 29, tzinfo=timezone.utc),
        "description": "Test deal for DLT integration: closed won, worth 75000 dollars.",
        "is_closed": True,
        "is_closed_won": True,
    },
    {
        "hubspot_id": "383784799934",
        "name": "DLT-Test-Deal-5-Closed-Lost",
        "amount": Decimal("100000"),
        "stage": Deal.Stage.CLOSED_LOST,
        "close_date": datetime(2026, 12, 20, tzinfo=timezone.utc),
        "description": "Test deal for DLT integration: closed lost, worth 100000 dollars.",
        "is_closed": True,
        "is_closed_won": False,
    },
]


class Command(BaseCommand):
    help = "Seed the 5 real HubSpot test-account deals (idempotent)."

    def handle(self, *args, **options):
        scan = ExtractionScan.objects.create(mode=ExtractionScan.Mode.SEED)
        for data in TEST_DEALS:
            Deal.objects.update_or_create(
                hubspot_id=data["hubspot_id"],
                defaults={
                    **data,
                    "pipeline": "default",
                    "currency_code": "USD",
                    "source": Deal.Source.SEED,
                    "last_scan": scan,
                    "raw_properties": {
                        "seeded_from": "test-results/deal-ids.md",
                        "hubspot_test_account_portal": "248573113",
                    },
                },
            )
        scan.status = ExtractionScan.Status.COMPLETED
        scan.records_extracted = len(TEST_DEALS)
        scan.finished_at = dj_timezone.now()
        scan.save()
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(TEST_DEALS)} test-account deals "
                f"(total $255,000). Scan #{scan.pk}."
            )
        )
