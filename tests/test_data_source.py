"""Offline tests: transformation, checkpoint resume, extraction, HTTP API."""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.data_source import CheckpointStore, deals_resource, transform_deal  # noqa: E402
from services.extraction_service import ExtractionService  # noqa: E402
from services.mock_hubspot import SAMPLE_DEALS, MockHubSpotAPIService  # noqa: E402


class TestTransformDeal(unittest.TestCase):
    def test_types_and_metadata(self):
        row = transform_deal(SAMPLE_DEALS[3], tenant_id="t1", scan_id="scan-1")
        self.assertEqual(row["deal_id"], "SAMPLE-DEAL-4")
        self.assertEqual(row["amount"], 75000.0)
        self.assertEqual(row["deal_stage"], "closedwon")
        self.assertIs(row["is_closed"], True)
        self.assertIs(row["is_closed_won"], True)
        self.assertTrue(row["close_date"].startswith("2026-12-20"))
        self.assertEqual(row["_tenant_id"], "t1")
        self.assertEqual(row["_scan_id"], "scan-1")
        self.assertIn("_extracted_at", row)
        self.assertEqual(row["raw_properties"]["dealname"], "SAMPLE - Enterprise Package")

    def test_epoch_ms_and_bad_amount(self):
        raw = {
            "id": "X1",
            "properties": {"amount": "not-a-number", "closedate": "1767225600000"},
        }
        row = transform_deal(raw)
        self.assertIsNone(row["amount"])
        self.assertTrue(row["close_date"].startswith("2026-01-01"))


class TestCheckpointResume(unittest.TestCase):
    def test_interrupt_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            checkpoint = os.path.join(tmp, "checkpoint.json")
            service = MockHubSpotAPIService()
            # First run: consume page 1 (2 records) plus one record of page 2,
            # then "interrupt" by closing the generator.
            gen = deals_resource(
                service, page_size=2, checkpoint_path=checkpoint, scan_id="s1"
            )
            first = [next(gen) for _ in range(3)]
            gen.close()
            state = CheckpointStore(checkpoint).load()
            self.assertIsNotNone(state)
            self.assertFalse(state["completed"])
            self.assertEqual(state["after"], "2")
            # Resume: continues from cursor "2" (at-least-once: SAMPLE-DEAL-3
            # may repeat; primary-key merge makes that safe).
            resumed = list(
                deals_resource(service, page_size=2, checkpoint_path=checkpoint, scan_id="s2")
            )
            resumed_ids = [r["deal_id"] for r in resumed]
            self.assertEqual(
                resumed_ids, ["SAMPLE-DEAL-3", "SAMPLE-DEAL-4", "SAMPLE-DEAL-5"]
            )
            self.assertEqual(
                [r["deal_id"] for r in first],
                ["SAMPLE-DEAL-1", "SAMPLE-DEAL-2", "SAMPLE-DEAL-3"],
            )
            final_state = CheckpointStore(checkpoint).load()
            self.assertTrue(final_state["completed"])


class TestExtractionService(unittest.TestCase):
    def test_mock_scan_stores_five_sample_deals(self):
        with tempfile.TemporaryDirectory() as tmp:
            extraction = ExtractionService(
                db_path=os.path.join(tmp, "test.db"),
                checkpoint_dir=os.path.join(tmp, "checkpoints"),
            )
            scan = extraction.run_scan(
                MockHubSpotAPIService(), page_size=2, mock=True
            )
            self.assertEqual(scan["status"], "completed")
            self.assertEqual(scan["records_extracted"], 5)
            self.assertTrue(scan["mock"])
            deals = extraction.list_deals()
            self.assertEqual(len(deals), 5)
            amounts = sorted(d["amount"] for d in deals)
            self.assertEqual(amounts, [5000.0, 25000.0, 50000.0, 75000.0, 100000.0])
            stages = {d["deal_stage"] for d in deals}
            self.assertTrue(
                {"qualifiedtobuy", "presentationscheduled", "closedwon", "closedlost"}
                <= stages
            )
            # Re-running upserts on the primary key instead of duplicating.
            extraction.run_scan(MockHubSpotAPIService(), page_size=100, mock=True)
            self.assertEqual(len(extraction.list_deals()), 5)
            self.assertEqual(extraction.health()["status"], "ok")


class TestHttpApi(unittest.TestCase):
    def test_health_docs_and_mock_scan(self):
        from app import create_server

        with tempfile.TemporaryDirectory() as tmp:
            extraction = ExtractionService(
                db_path=os.path.join(tmp, "api.db"),
                checkpoint_dir=os.path.join(tmp, "checkpoints"),
            )
            server, _ = create_server(host="127.0.0.1", port=0, extraction=extraction)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_address[1]}"
            try:
                with urllib.request.urlopen(f"{base}/health", timeout=5) as resp:
                    health = json.loads(resp.read())
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["service"], "hubspot_deals")

                with urllib.request.urlopen(f"{base}/docs/", timeout=5) as resp:
                    self.assertIn(b"api-documentation.md", resp.read())

                request = urllib.request.Request(
                    f"{base}/api/scans",
                    data=json.dumps({"mock": True, "page_size": 2}).encode(),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(request, timeout=5) as resp:
                    self.assertEqual(resp.status, 201)
                    scan = json.loads(resp.read())
                self.assertEqual(scan["records_extracted"], 5)

                with urllib.request.urlopen(
                    f"{base}/api/scans/{scan['scan_id']}", timeout=5
                ) as resp:
                    self.assertEqual(json.loads(resp.read())["status"], "completed")

                with urllib.request.urlopen(f"{base}/api/deals", timeout=5) as resp:
                    payload = json.loads(resp.read())
                self.assertEqual(payload["count"], 5)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
