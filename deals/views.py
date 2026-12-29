"""REST API views (documented automatically in Swagger UI)."""

from decimal import Decimal

from django.db.models import Count, Sum
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from .extraction import LiveTokenMissing, run_extraction
from .models import Deal, ExtractionScan
from .serializers import (
    DealSerializer,
    DealStatsSerializer,
    ExtractionScanSerializer,
    ScanCreateSerializer,
)


@extend_schema(
    summary="Health check",
    responses={200: {"type": "object", "properties": {
        "status": {"type": "string"}, "service": {"type": "string"},
        "deals": {"type": "integer"}}}},
)
@api_view(["GET"])
def health(request):
    """Liveness probe: service status + stored deal count."""
    return Response(
        {"status": "ok", "service": "hubspot-deals-django", "deals": Deal.objects.count()}
    )


class DealViewSet(viewsets.ReadOnlyModelViewSet):
    """List and inspect extracted/seeded HubSpot deals.

    Filter with ?stage=closedwon or ?source=seed|mock|live.
    """

    serializer_class = DealSerializer
    lookup_field = "hubspot_id"

    def get_queryset(self):
        qs = Deal.objects.all()
        stage = self.request.query_params.get("stage")
        source = self.request.query_params.get("source")
        if stage:
            qs = qs.filter(stage=stage)
        if source:
            qs = qs.filter(source=source)
        return qs

    @extend_schema(
        summary="Deal statistics by stage (visualization data)",
        responses=DealStatsSerializer,
    )
    @action(detail=False, methods=["get"], url_path="stats")
    def stats(self, request):
        """Totals by stage — ready to feed a bar/pie chart."""
        rows = (
            Deal.objects.values("stage")
            .annotate(deal_count=Count("id"), total_amount=Sum("amount"))
            .order_by("stage")
        )
        by_stage = [
            {
                "stage": row["stage"],
                "stage_display": Deal.Stage(row["stage"]).label
                if row["stage"] in Deal.Stage.values
                else row["stage"],
                "deal_count": row["deal_count"],
                "total_amount": row["total_amount"] or Decimal("0"),
            }
            for row in rows
        ]
        totals = Deal.objects.aggregate(
            total_deals=Count("id"), total_amount=Sum("amount")
        )

        def stage_total(stage):
            return (
                Deal.objects.filter(stage=stage).aggregate(t=Sum("amount"))["t"]
                or Decimal("0")
            )

        payload = {
            "total_deals": totals["total_deals"],
            "total_amount": totals["total_amount"] or Decimal("0"),
            "closed_won_amount": stage_total(Deal.Stage.CLOSED_WON),
            "closed_lost_amount": stage_total(Deal.Stage.CLOSED_LOST),
            "by_stage": by_stage,
        }
        return Response(DealStatsSerializer(payload).data)


class ExtractionScanViewSet(viewsets.ReadOnlyModelViewSet):
    """Extraction scans: list/inspect, and POST to trigger a new scan."""

    queryset = ExtractionScan.objects.all()
    serializer_class = ExtractionScanSerializer

    @extend_schema(
        summary="Trigger an extraction scan",
        request=ScanCreateSerializer,
        responses={201: ExtractionScanSerializer},
    )
    def create(self, request):
        serializer = ScanCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            scan = run_extraction(
                mode=serializer.validated_data["mode"],
                page_size=serializer.validated_data["page_size"],
            )
        except LiveTokenMissing as exc:
            return Response(
                {"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as exc:  # HubSpot API / network failure
            return Response(
                {"detail": f"Extraction failed: {exc}"},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(
            ExtractionScanSerializer(scan).data, status=status.HTTP_201_CREATED
        )
