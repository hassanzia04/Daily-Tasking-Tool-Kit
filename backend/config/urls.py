from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from apps.core.views import (
    LoginView, LogoutView, MeView, ChangePasswordView,
    UserListView, UserDetailView, ReportConfigView, ServiceReminderPreviewView,
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/login/', LoginView.as_view()),
    path('api/auth/logout/', LogoutView.as_view()),
    path('api/auth/me/', MeView.as_view()),
    path('api/auth/change-password/', ChangePasswordView.as_view()),
    path('api/admin/users/', UserListView.as_view()),
    path('api/admin/users/<int:pk>/', UserDetailView.as_view()),
    path('api/admin/report-config/', ReportConfigView.as_view()),
    path('api/admin/service-reminders/preview/', ServiceReminderPreviewView.as_view()),
    path('api/core/', include('apps.core.urls')),
    path('api/fleet/', include('apps.fleet.urls')),
    path('api/drivers/', include('apps.drivers.urls')),
    path('api/projects/', include('apps.projects.urls')),
    path('api/operations/', include('apps.operations.urls')),
    path('api/documents/', include('apps.documents.urls')),
    path('api/preventive/', include('apps.preventive.urls')),
    path('api/kpis/', include('apps.kpis.urls')),
    path('api-auth/', include('rest_framework.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
