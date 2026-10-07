from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    AssetComplianceView, ComplianceDashboardView, ComplianceOverrideViewSet, ComplianceSettingsView, CompliancePackView, DocumentTypeViewSet,
    DocumentViewSet, ExpiryDigestView, SourceFileViewSet,
)

router = DefaultRouter()
router.register(r'types', DocumentTypeViewSet, basename='document-type')
router.register(r'sources', SourceFileViewSet, basename='document-source')
router.register(r'documents', DocumentViewSet, basename='document')
router.register(r'overrides', ComplianceOverrideViewSet, basename='compliance-override')

urlpatterns = router.urls + [
    path('compliance/', AssetComplianceView.as_view(), name='document-compliance'),
    path('pack/', CompliancePackView.as_view(), name='document-pack'),
    path('dashboard/', ComplianceDashboardView.as_view(), name='document-dashboard'),
    path('digest/', ExpiryDigestView.as_view(), name='document-digest'),
    path('settings/', ComplianceSettingsView.as_view(), name='document-settings'),
]
