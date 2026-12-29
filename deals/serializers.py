"""DRF serializers — these also drive the Swagger/OpenAPI schema."""

from rest_framework import serializers

from .models import Deal, ExtractionScan


class DealSerializer(serializers.ModelSerializer):
    stage_display = serializers.CharField(source="get_stage_display", read_only=True)

    class Meta:
        model = Deal
        fields = [
            "id",
            "hubspot_id",
            "name",
            "amount",
            "stage",
            "stage_display",
            "pipeline",
            "deal_type",
            "close_date",
            "description",
            "currency_code",
            "is_closed",
            "is_closed_won",
            "stage_probability",
            "raw_properties",
            "source",
            "last_scan",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ExtractionScanSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExtractionScan
        fields = [
            "id",
            "mode",
            "status",
            "records_extracted",
            "error",
            "started_at",
            "finished_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "records_extracted",
            "error",
            "started_at",
            "finished_at",
        ]


class ScanCreateSerializer(serializers.Serializer):
    """Request body for POST /api/scans/."""

    mode = serializers.ChoiceField(
        choices=["mock", "live"],
        default="mock",
        help_text=(
            "mock = clearly-labelled SAMPLE deals (offline). "
            "live = real HubSpot API, requires HUBSPOT_ACCESS_TOKEN in .env."
        ),
    )
    page_size = serializers.IntegerField(min_value=1, max_value=100, default=100)


class StageStatsSerializer(serializers.Serializer):
    stage = serializers.CharField()
    stage_display = serializers.CharField()
    deal_count = serializers.IntegerField()
    total_amount = serializers.DecimalField(max_digits=16, decimal_places=2)


class DealStatsSerializer(serializers.Serializer):
    """Visualization-ready aggregates (totals by stage)."""

    total_deals = serializers.IntegerField()
    total_amount = serializers.DecimalField(max_digits=16, decimal_places=2)
    closed_won_amount = serializers.DecimalField(max_digits=16, decimal_places=2)
    closed_lost_amount = serializers.DecimalField(max_digits=16, decimal_places=2)
    by_stage = StageStatsSerializer(many=True)
