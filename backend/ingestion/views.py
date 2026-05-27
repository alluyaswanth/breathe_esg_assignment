from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.authtoken.models import Token
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from emissions.models import IngestionBatch, Tenant, TenantUser, ParseError
from .ingestor import ingest_batch
import logging

logger = logging.getLogger(__name__)


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        username = request.data.get('username')
        password = request.data.get('password')
        user = authenticate(username=username, password=password)
        if user:
            token, _ = Token.objects.get_or_create(user=user)
            membership = TenantUser.objects.filter(user=user).select_related('tenant').first()
            return Response({
                'token': token.key,
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'full_name': user.get_full_name(),
                    'email': user.email,
                },
                'tenant': {
                    'id': str(membership.tenant.id),
                    'name': membership.tenant.name,
                    'slug': membership.tenant.slug,
                } if membership else None,
                'role': membership.role if membership else None,
            })
        return Response({'error': 'Invalid credentials'}, status=401)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        membership = TenantUser.objects.filter(user=request.user).select_related('tenant').first()
        return Response({
            'user': {
                'id': request.user.id,
                'username': request.user.username,
                'full_name': request.user.get_full_name(),
                'email': request.user.email,
            },
            'tenant': {
                'id': str(membership.tenant.id),
                'name': membership.tenant.name,
                'slug': membership.tenant.slug,
            } if membership else None,
            'role': membership.role if membership else None,
        })


class UploadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        source_type = request.data.get('source_type')
        country_code = request.data.get('country_code', 'IN')
        file_obj = request.FILES.get('file')

        if not source_type:
            return Response({'error': 'source_type is required'}, status=400)
        if not file_obj:
            return Response({'error': 'file is required'}, status=400)

        valid_source_types = ['sap_idoc', 'utility_csv', 'travel_csv']
        if source_type not in valid_source_types:
            return Response({'error': f'source_type must be one of {valid_source_types}'}, status=400)

        # Get tenant
        membership = TenantUser.objects.filter(user=request.user).select_related('tenant').first()
        if not membership:
            return Response({'error': 'User has no tenant'}, status=400)

        tenant = membership.tenant

        # Create batch
        batch = IngestionBatch.objects.create(
            tenant=tenant,
            source_type=source_type,
            uploaded_by=request.user,
            original_filename=file_obj.name,
            file=file_obj,
        )

        # Run ingestion synchronously (would be async in production)
        try:
            file_content = file_obj.read()
            result = ingest_batch(batch, file_content, country_code=country_code)
        except Exception as e:
            logger.exception(f"Ingestion error for batch {batch.id}")
            return Response({'error': str(e), 'batch_id': str(batch.id)}, status=500)

        return Response({
            'batch_id': str(batch.id),
            'status': batch.status,
            'total': result.get('total', 0),
            'created': result.get('created', 0),
            'failed': result.get('failed', 0),
        })


class ParseErrorView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, batch_id):
        errors = ParseError.objects.filter(batch_id=batch_id).order_by('row_number')
        return Response([{
            'row': e.row_number,
            'error_type': e.error_type,
            'error_detail': e.error_detail,
            'raw_row': e.raw_row,
        } for e in errors])
