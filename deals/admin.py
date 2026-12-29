from django.contrib import admin

from .models import Deal, ExtractionScan


@admin.register(Deal)
class DealAdmin(admin.ModelAdmin):
    list_display = ("name", "hubspot_id", "amount", "stage", "source", "close_date")
    list_filter = ("stage", "source", "is_closed", "is_closed_won")
    search_fields = ("name", "hubspot_id", "description")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ExtractionScan)
class ExtractionScanAdmin(admin.ModelAdmin):
    list_display = ("id", "mode", "status", "records_extracted", "started_at", "finished_at")
    list_filter = ("mode", "status")
    readonly_fields = ("started_at", "finished_at")
