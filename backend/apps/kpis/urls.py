from django.urls import path

from .views import KpiAccessView, KpiActualsView, KpiReportView, KpiTargetsView, KpiYearView

urlpatterns = [
    path('report/', KpiReportView.as_view(), name='kpi-report'),
    path('actuals/', KpiActualsView.as_view(), name='kpi-actuals'),
    path('year/', KpiYearView.as_view(), name='kpi-year'),
    path('targets/', KpiTargetsView.as_view(), name='kpi-targets'),
    path('access/', KpiAccessView.as_view(), name='kpi-access'),
]
