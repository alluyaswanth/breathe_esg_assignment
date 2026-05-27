from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import EmissionRecordViewSet, IngestionBatchViewSet

router = DefaultRouter()
router.register('records', EmissionRecordViewSet, basename='record')
router.register('batches', IngestionBatchViewSet, basename='batch')

urlpatterns = [
    path('emissions/', include(router.urls)),
]
