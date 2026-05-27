from django.urls import path
from .views import LoginView, MeView, UploadView, ParseErrorView

urlpatterns = [
    path('auth/login/', LoginView.as_view()),
    path('auth/me/', MeView.as_view()),
    path('upload/', UploadView.as_view()),
    path('batches/<str:batch_id>/errors/', ParseErrorView.as_view()),
]
