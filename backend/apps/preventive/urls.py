from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register(r'services', views.ServiceRecordViewSet, basename='pm-service')
router.register(r'readings', views.OdometerReadingViewSet, basename='pm-reading')
router.register(r'service-plans', views.ServicePlanViewSet, basename='pm-service-plan')
router.register(r'jobs', views.OneOffJobViewSet, basename='pm-job')

urlpatterns = [
    path('plan/', views.PlanView.as_view()),
    path('plan/export/', views.PlanExportView.as_view()),
    path('trucks/<int:pk>/settings/', views.TruckSettingsView.as_view()),
    path('trucks/assign-workshop/', views.AssignWorkshopView.as_view()),
    path('job-status/', views.JobStatusView.as_view()),
    path('settings/', views.SettingsView.as_view()),
    path('settings/sync-now/', views.SyncNowView.as_view()),
    path('import/', views.ImportView.as_view()),
    path('truck-makes/', views.TruckMakesView.as_view()),
] + router.urls
