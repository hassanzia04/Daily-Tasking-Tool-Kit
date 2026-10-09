from django.conf import settings
from django.db import models

# key, label, 'revenue' (higher is better) or 'cost' (lower is better),
# and whether the tracker gives an estimate for it
KPIS = [
    ('total_revenue', 'Total Transport Revenue', 'revenue', True),
    ('own_revenue', 'Own Trucks Revenue', 'revenue', True),
    ('outsourced_revenue', 'Outsourced Trucks Revenue', 'revenue', True),
    ('maintenance_cost', 'Maintenance Cost', 'cost', False),
    ('yard_revenue', 'Container Yard Revenue', 'revenue', False),
]
KPI_KEYS = [k[0] for k in KPIS]


def _amount():
    return models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)


class KpiMonth(models.Model):
    """One month of company-wide KPIs. Targets are set by HOD a year at a time;
    actuals are filled in by the users who can see the report. Blank = not set yet."""
    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()

    total_revenue_target = _amount()
    total_revenue_actual = _amount()
    own_revenue_target = _amount()
    own_revenue_actual = _amount()
    outsourced_revenue_target = _amount()
    outsourced_revenue_actual = _amount()
    maintenance_cost_target = _amount()
    maintenance_cost_actual = _amount()
    yard_revenue_target = _amount()
    yard_revenue_actual = _amount()

    targets_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    targets_updated_at = models.DateTimeField(null=True, blank=True)
    actuals_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    actuals_updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['year', 'month']
        constraints = [
            models.UniqueConstraint(fields=['year', 'month'], name='kpi_unique_year_month'),
        ]

    def __str__(self):
        return f'KPIs {self.year}-{self.month:02d}'
