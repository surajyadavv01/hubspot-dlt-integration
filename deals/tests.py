"""Django tests for models, API endpoints, scans and Swagger docs."""

from decimal import Decimal
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import Deal, ExtractionScan


class DealModelTests(TestCase):
    def test_seed_command_creates_five_real_test_deals(self):
        call_command("seed_test_deals")
        self.assertEqual(Deal.objects.count(), 5)
        deal = Deal.objects.get(hubspot_id="384649253613")
        self.assertEqual(deal.amount, Decimal("5000"))
        self.assertEqual(deal.stage, Deal.Stage.QUALIFIED_TO_BUY)
        self.assertEqual(deal.source, Deal.Source.SEED)
        total = sum(d.amount for d in Deal.objects.all())
        self.assertEqual(total, Decimal("255000"))

    def test_seed_command_is_idempotent(self):
        call_command("seed_test_deals")
        call_command("seed_test_deals")
        self.assertEqual(Deal.objects.count(), 5)


class DealAPITests(TestCase):
    def setUp(self):
        call_command("seed_test_deals")
        self.client = APIClient()

    def test_health(self):
        resp = self.client.get("/api/health/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["status"], "ok")
        self.assertEqual(resp.data["deals"], 5)

    def test_list_and_detail(self):
        resp = self.client.get("/api/deals/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["count"], 5)
        resp = self.client.get("/api/deals/384703454935/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["stage"], "closedwon")
        self.assertEqual(resp.data["stage_display"], "Closed Won")

    def test_stage_filter(self):
        resp = self.client.get("/api/deals/?stage=closedlost")
        self.assertEqual(resp.data["count"], 1)
        self.assertEqual(resp.data["results"][0]["hubspot_id"], "383784799934")

    def test_stats_visualization_data(self):
        resp = self.client.get("/api/deals/stats/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["total_deals"], 5)
        self.assertEqual(Decimal(resp.data["total_amount"]), Decimal("255000"))
        self.assertEqual(Decimal(resp.data["closed_won_amount"]), Decimal("75000"))
        self.assertEqual(len(resp.data["by_stage"]), 5)


class ScanAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_mock_scan_stores_sample_deals(self):
        resp = self.client.post("/api/scans/", {"mode": "mock"}, format="json")
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["status"], "completed")
        self.assertEqual(resp.data["records_extracted"], 5)
        sample = Deal.objects.filter(source=Deal.Source.MOCK)
        self.assertEqual(sample.count(), 5)
        self.assertTrue(all(d.hubspot_id.startswith("SAMPLE-") for d in sample))

    @override_settings(HUBSPOT_ACCESS_TOKEN="")
    def test_live_scan_without_token_is_rejected(self):
        with patch.dict("os.environ", {}, clear=False):
            resp = self.client.post("/api/scans/", {"mode": "live"}, format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("HUBSPOT_ACCESS_TOKEN", resp.data["detail"])
        scan = ExtractionScan.objects.latest("started_at")
        self.assertEqual(scan.status, ExtractionScan.Status.FAILED)

    def test_scan_list(self):
        self.client.post("/api/scans/", {"mode": "mock"}, format="json")
        resp = self.client.get("/api/scans/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["count"], 1)


class SwaggerDocsTests(TestCase):
    def test_openapi_schema_and_swagger_ui(self):
        schema = self.client.get("/api/schema/")
        self.assertEqual(schema.status_code, 200)
        docs = self.client.get("/api/docs/")
        self.assertEqual(docs.status_code, 200)
