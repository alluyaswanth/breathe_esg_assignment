from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.utils import timezone
from django.db.models import Sum, Count, Q
from .models import Tenant, EmissionRecord, IngestionBatch, EmissionFactor, TenantUser
from .serializers import (
    TenantSerializer, EmissionRecordSerializer, IngestionBatchSerializer,
    ReviewActionSerializer, DashboardStatsSerializer, EmissionFactorSerializer
)


def get_tenant(request):
    """Get the tenant for the current user. In a real app, this would come from
    JWT claims or a middleware. Here we take the first tenant the user belongs to,
    or use a query param for demo purposes."""
    tenant_slug = request.query_params.get('tenant')
    if tenant_slug:
        try:
            membership = TenantUser.objects.get(user=request.user, tenant__slug=tenant_slug)
            return membership.tenant
        except TenantUser.DoesNotExist:
            pass
    # Fall back to first tenant
    membership = TenantUser.objects.filter(user=request.user).select_related('tenant').first()
    if membership:
        return membership.tenant
    return None


class EmissionRecordViewSet(viewsets.ModelViewSet):
    serializer_class = EmissionRecordSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        tenant = get_tenant(self.request)
        if not tenant:
            return EmissionRecord.objects.none()
        qs = EmissionRecord.objects.filter(tenant=tenant).select_related(
            'batch', 'reviewed_by', 'edited_by', 'emission_factor_used'
        )
        # Filtering
        scope = self.request.query_params.get('scope')
        if scope:
            qs = qs.filter(scope=scope)
        review_status = self.request.query_params.get('review_status')
        if review_status:
            qs = qs.filter(review_status=review_status)
        source_type = self.request.query_params.get('source_type')
        if source_type:
            qs = qs.filter(batch__source_type=source_type)
        anomaly = self.request.query_params.get('anomaly')
        if anomaly == 'true':
            qs = qs.filter(has_anomaly=True)
        batch_id = self.request.query_params.get('batch')
        if batch_id:
            qs = qs.filter(batch_id=batch_id)
        return qs

    @action(detail=False, methods=['post'])
    def bulk_review(self, request):
        """Approve, flag, or lock multiple records at once."""
        serializer = ReviewActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        tenant = get_tenant(request)
        record_ids = data.get('record_ids', [])
        action_name = data['action']
        notes = data.get('notes', '')

        qs = EmissionRecord.objects.filter(tenant=tenant, id__in=record_ids, is_locked=False)

        STATUS_MAP = {
            'approve': 'approved',
            'flag': 'flagged',
            'reject': 'rejected',
        }

        if action_name == 'lock':
            # Only approved records can be locked
            qs = qs.filter(review_status='approved')
            qs.update(
                is_locked=True,
                locked_by=request.user,
                locked_at=timezone.now(),
                review_status='locked',
            )
        elif action_name in STATUS_MAP:
            qs.update(
                review_status=STATUS_MAP[action_name],
                reviewed_by=request.user,
                reviewed_at=timezone.now(),
                review_notes=notes,
            )

        return Response({'updated': qs.count(), 'action': action_name})

    @action(detail=True, methods=['post'])
    def review(self, request, pk=None):
        record = self.get_object()
        if record.is_locked:
            return Response({'error': 'Record is locked.'}, status=400)

        serializer = ReviewActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        action_name = data['action']
        notes = data.get('notes', '')

        STATUS_MAP = {'approve': 'approved', 'flag': 'flagged', 'reject': 'rejected'}

        if action_name == 'lock':
            if record.review_status != 'approved':
                return Response({'error': 'Only approved records can be locked.'}, status=400)
            record.is_locked = True
            record.locked_by = request.user
            record.locked_at = timezone.now()
            record.review_status = 'locked'
        elif action_name in STATUS_MAP:
            record.review_status = STATUS_MAP[action_name]
            record.reviewed_by = request.user
            record.reviewed_at = timezone.now()
            record.review_notes = notes

        record.save()
        return Response(EmissionRecordSerializer(record).data)

    @action(detail=False, methods=['get'])
    def dashboard_stats(self, request):
        tenant = get_tenant(request)
        if not tenant:
            return Response({'error': 'No tenant found'}, status=400)

        qs = EmissionRecord.objects.filter(tenant=tenant)
        totals = qs.aggregate(
            total=Count('id'),
            pending=Count('id', filter=Q(review_status='pending')),
            approved=Count('id', filter=Q(review_status='approved')),
            flagged=Count('id', filter=Q(review_status='flagged')),
            rejected=Count('id', filter=Q(review_status='rejected')),
            locked=Count('id', filter=Q(review_status='locked')),
            total_co2e=Sum('co2e_kg'),
            s1_co2e=Sum('co2e_kg', filter=Q(scope=1)),
            s2_co2e=Sum('co2e_kg', filter=Q(scope=2)),
            s3_co2e=Sum('co2e_kg', filter=Q(scope=3)),
            anomalies=Count('id', filter=Q(has_anomaly=True)),
        )
        batches_count = IngestionBatch.objects.filter(tenant=tenant).count()

        return Response({
            'total_records': totals['total'],
            'pending_count': totals['pending'],
            'approved_count': totals['approved'],
            'flagged_count': totals['flagged'],
            'rejected_count': totals['rejected'],
            'locked_count': totals['locked'],
            'total_co2e_kg': float(totals['total_co2e'] or 0),
            'scope1_co2e_kg': float(totals['s1_co2e'] or 0),
            'scope2_co2e_kg': float(totals['s2_co2e'] or 0),
            'scope3_co2e_kg': float(totals['s3_co2e'] or 0),
            'batches_count': batches_count,
            'anomaly_count': totals['anomalies'],
        })


class IngestionBatchViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = IngestionBatchSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        tenant = get_tenant(self.request)
        if not tenant:
            return IngestionBatch.objects.none()
        return IngestionBatch.objects.filter(tenant=tenant).order_by('-uploaded_at')
