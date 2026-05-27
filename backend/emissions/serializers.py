from rest_framework import serializers
from django.contrib.auth.models import User
from .models import Tenant, EmissionRecord, IngestionBatch, ParseError, EmissionFactor


class TenantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ['id', 'name', 'slug', 'created_at']


class EmissionFactorSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmissionFactor
        fields = '__all__'


class ParseErrorSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParseError
        fields = '__all__'


class IngestionBatchSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.SerializerMethodField()
    source_type_display = serializers.CharField(source='get_source_type_display', read_only=True)

    class Meta:
        model = IngestionBatch
        fields = [
            'id', 'tenant', 'source_type', 'source_type_display',
            'uploaded_by', 'uploaded_by_name', 'uploaded_at',
            'original_filename', 'status',
            'row_count_raw', 'row_count_success', 'row_count_failed',
            'error_summary',
        ]

    def get_uploaded_by_name(self, obj):
        if obj.uploaded_by:
            return obj.uploaded_by.get_full_name() or obj.uploaded_by.username
        return None


class EmissionRecordSerializer(serializers.ModelSerializer):
    scope_display = serializers.CharField(source='get_scope_display', read_only=True)
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    review_status_display = serializers.CharField(source='get_review_status_display', read_only=True)
    reviewed_by_name = serializers.SerializerMethodField()
    batch_source_type = serializers.CharField(source='batch.source_type', read_only=True)

    class Meta:
        model = EmissionRecord
        fields = [
            'id', 'tenant', 'batch', 'batch_source_type',
            'scope', 'scope_display', 'category', 'category_display',
            'activity_type', 'activity_date',
            'reporting_period_start', 'reporting_period_end',
            'facility_code', 'facility_name', 'cost_center', 'country_code',
            'raw_quantity', 'raw_unit', 'raw_description', 'raw_source_id',
            'normalized_quantity', 'normalized_unit',
            'co2e_kg', 'original_co2e_kg',
            'has_anomaly', 'anomaly_reason',
            'review_status', 'review_status_display',
            'reviewed_by', 'reviewed_by_name', 'reviewed_at', 'review_notes',
            'is_edited', 'edited_by', 'edited_at', 'edit_notes',
            'is_locked', 'locked_at',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'tenant', 'batch', 'created_at', 'updated_at',
            'raw_quantity', 'raw_unit', 'raw_source_id',
            'normalized_quantity', 'normalized_unit',
            'is_locked', 'locked_at', 'locked_by',
        ]

    def get_reviewed_by_name(self, obj):
        if obj.reviewed_by:
            return obj.reviewed_by.get_full_name() or obj.reviewed_by.username
        return None

    def update(self, instance, validated_data):
        if instance.is_locked:
            raise serializers.ValidationError("This record is locked and cannot be edited.")
        return super().update(instance, validated_data)


class ReviewActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['approve', 'flag', 'reject', 'lock'])
    notes = serializers.CharField(required=False, allow_blank=True)
    record_ids = serializers.ListField(
        child=serializers.UUIDField(),
        required=False
    )


class DashboardStatsSerializer(serializers.Serializer):
    total_records = serializers.IntegerField()
    pending_count = serializers.IntegerField()
    approved_count = serializers.IntegerField()
    flagged_count = serializers.IntegerField()
    rejected_count = serializers.IntegerField()
    locked_count = serializers.IntegerField()
    total_co2e_kg = serializers.FloatField()
    scope1_co2e_kg = serializers.FloatField()
    scope2_co2e_kg = serializers.FloatField()
    scope3_co2e_kg = serializers.FloatField()
    batches_count = serializers.IntegerField()
    anomaly_count = serializers.IntegerField()
