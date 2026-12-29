from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import DealViewSet, ExtractionScanViewSet, health

router = DefaultRouter()
router.register("deals", DealViewSet, basename="deal")
router.register("scans", ExtractionScanViewSet, basename="scan")

urlpatterns = [
    path("health/", health, name="health"),
    path("", include(router.urls)),
]
