"""Models for HubSpot deals and extraction scans.

``Deal`` mirrors the HubSpot CRM Deals object (see
docs/database-schema.md) so extracted rows map 1:1 onto Django fields.
``ExtractionScan`` records every extraction run (mock / live / seed) for
auditing, exactly like the scans table in the original DLT service.
"""

from django.db import models


class ExtractionScan(models.Model):
    """One extraction run against HubSpot (or the SAMPLE mock)."""

    class Mode(models.TextChoices):
        MOCK = "mock", "Mock (SAMPLE data)"
        LIVE = "live", "Live HubSpot API"
        SEED = "seed", "Seed (test-account deals)"

    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.MOCK)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.RUNNING
    )
    records_extracted = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"Scan #{self.pk} ({self.mode}, {self.status}, {self.records_extracted} deals)"


class Deal(models.Model):
    """A HubSpot CRM deal, stored locally after extraction/seeding."""

    class Stage(models.TextChoices):
        QUALIFIED_TO_BUY = "qualifiedtobuy", "Qualified To Buy"
        PRESENTATION_SCHEDULED = "presentationscheduled", "Presentation Scheduled"
        DECISION_MAKER_BOUGHT_IN = (
            "decisionmakerboughtin",
            "Decision Maker Bought-In",
        )
        CONTRACT_SENT = "contractsent", "Contract Sent"
        CLOSED_WON = "closedwon", "Closed Won"
        CLOSED_LOST = "closedlost", "Closed Lost"

    class Source(models.TextChoices):
        SEED = "seed", "Seed (HubSpot test account)"
        MOCK = "mock", "Mock SAMPLE extraction"
        LIVE = "live", "Live HubSpot extraction"

    # HubSpot object id, kept as text (HubSpot ids exceed 32-bit ints).
    hubspot_id = models.CharField(max_length=64, unique=True, db_index=True)
    name = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    stage = models.CharField(max_length=64, choices=Stage.choices, db_index=True)
    pipeline = models.CharField(max_length=64, default="default")
    deal_type = models.CharField(max_length=64, blank=True, default="")
    close_date = models.DateTimeField(null=True, blank=True)
    description = models.TextField(blank=True, default="")
    currency_code = models.CharField(max_length=8, default="USD")
    is_closed = models.BooleanField(default=False)
    is_closed_won = models.BooleanField(default=False)
    stage_probability = models.DecimalField(
        max_digits=5, decimal_places=4, null=True, blank=True
    )
    # Full original HubSpot properties, so nothing is ever lost.
    raw_properties = models.JSONField(default=dict, blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.SEED)
    last_scan = models.ForeignKey(
        ExtractionScan,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deals",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-amount", "name"]
        indexes = [models.Index(fields=["stage", "-amount"])]

    def __str__(self):
        return f"{self.name} ({self.hubspot_id}) — {self.amount} {self.currency_code}"
