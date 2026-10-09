from django.urls import path

from .views import KpiAccessView, KpiActualsView, KpiReportView, KpiTargetsView

urlpatterns = [
    path('report/', KpiReportView.as_view(), name='kpi-report'),
    path('actuals/', KpiActualsView.as_view(), name='kpi-actuals'),
    path('targets/', KpiTargetsView.as_view(), name='kpi-targets'),
    path('access/', KpiAccessView.as_view(), name='kpi-access'),
]
