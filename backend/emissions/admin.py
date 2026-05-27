from django.contrib import admin
from .models import Tenant, TenantUser, EmissionRecord, IngestionBatch, EmissionFactor, ParseError, UnitConversion

admin.site.register(Tenant)
admin.site.register(TenantUser)
admin.site.register(EmissionFactor)
admin.site.register(UnitConversion)

@admin.register(IngestionBatch)
class IngestionBatchAdmin(admin.ModelAdmin):
    list_display = ['id', 'tenant', 'source_type', 'status', 'row_count_raw', 'row_count_success', 'uploaded_at']
    list_filter = ['source_type', 'status', 'tenant']

@admin.register(EmissionRecord)
class EmissionRecordAdmin(admin.ModelAdmin):
    list_display = ['id', 'tenant', 'category', 'scope', 'activity_date', 'co2e_kg', 'review_status']
    list_filter = ['scope', 'review_status', 'has_anomaly', 'tenant']

@admin.register(ParseError)
class ParseErrorAdmin(admin.ModelAdmin):
    list_display = ['batch', 'row_number', 'error_type', 'error_detail']
