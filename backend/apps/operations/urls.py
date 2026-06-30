from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import (
    TripViewSet, MaintenanceViewSet, WorkshopViewSet,
    DriverAttendanceViewSet, SubcontractorViewSet, SubcontractorTripViewSet,
    DailyReportView, MonthlyReportView, AISummaryView,
    MaintenanceDailyReportView, MaintenanceMonthlyReportView,
    UtilizationReportView,
    MonthlyAttendanceReportView,
    DailyAttendanceReportView,
    SendDailyReportEmailView,
)

router = DefaultRouter()
router.register(r'trips', TripViewSet)
router.register(r'maintenance', MaintenanceViewSet)
router.register(r'workshops', WorkshopViewSet)
router.register(r'attendance', DriverAttendanceViewSet)
router.register(r'subcontractors', SubcontractorViewSet)
router.register(r'subcon-trips', SubcontractorTripViewSet)

urlpatterns = router.urls + [
    path('reports/daily/', DailyReportView.as_view(), name='report-daily'),
    path('reports/monthly/', MonthlyReportView.as_view(), name='report-monthly'),
    path('reports/ai-summary/', AISummaryView.as_view(), name='report-ai-summary'),
    path('reports/maintenance/daily/', MaintenanceDailyReportView.as_view(), name='report-maintenance-daily'),
    path('reports/maintenance/monthly/', MaintenanceMonthlyReportView.as_view(), name='report-maintenance-monthly'),
    path('reports/utilization/', UtilizationReportView.as_view(), name='report-utilization'),
    path('reports/attendance/monthly/', MonthlyAttendanceReportView.as_view(), name='report-attendance-monthly'),
    path('reports/attendance/daily/', DailyAttendanceReportView.as_view(), name='report-attendance-daily'),
    path('reports/daily/send-email/', SendDailyReportEmailView.as_view(), name='report-daily-send-email'),
]
