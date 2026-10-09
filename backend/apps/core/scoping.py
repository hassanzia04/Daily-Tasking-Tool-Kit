"""Department scope for operations data — trips, VOR, attendance, leave and the
reports built on them.

A record belongs to the department its truck/vehicle/driver was in on the
record's date, the same way the reports already count departments, so a
transfer never moves history from one department to another:

  trip, trip override     → truck's department on the trip date
  VOR maintenance         → vehicle's department while it was off road
  attendance              → driver's department on that day
  leave, project assignment → driver's department during the period
  truck–trailer pairing   → truck's department while paired
  subcontractor trip      → the department it was logged for

Users with every department get every queryset unchanged.
"""
from datetime import date

from django.db.models import DateField, Exists, OuterRef, Q, Value
from django.db.models.functions import Coalesce

from . import departments
from .access import scoped_department_ids


def _assignments(kind):
    from apps.drivers.models import DriverDepartmentAssignment
    from apps.fleet.models import VehicleDepartmentAssignment
    if kind == 'vehicle':
        return VehicleDepartmentAssignment, 'vehicle'
    return DriverDepartmentAssignment, 'driver'


class Scope:
    """Per-request scope. Scope(user).trips() → the trips this user may see."""

    def __init__(self, user):
        self.ids = scoped_department_ids(user)

    @property
    def everything(self):
        return self.ids is None

    def _in_departments(self, queryset, kind, asset, start, end=None, open_end=False):
        """Keep rows whose asset was in one of the user's departments at some
        point between the row's start and end dates (end blank = still open)."""
        if self.ids is None:
            return queryset
        model, field = _assignments(kind)
        start_ref = OuterRef(start)
        if end is None:
            end_ref = start_ref
        elif open_end:
            end_ref = Coalesce(OuterRef(end), Value(date.max, output_field=DateField()))
        else:
            end_ref = OuterRef(end)
        covering = model.objects.filter(
            **{field: OuterRef(asset)}, department_id__in=self.ids,
        ).filter(
            Q(start_date__isnull=True) | Q(start_date__lte=end_ref)
        ).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=start_ref)
        )
        return queryset.filter(Exists(covering))

    # ── Operations records ───────────────────────────────────────────────────
    def trips(self, queryset=None):
        from apps.operations.models import Trip
        return self._in_departments(
            Trip.objects.all() if queryset is None else queryset, 'vehicle', 'truck', 'date')

    def subcon_trips(self, queryset=None):
        from apps.operations.models import SubcontractorTrip
        queryset = SubcontractorTrip.objects.all() if queryset is None else queryset
        return queryset if self.ids is None else queryset.filter(department_id__in=self.ids)

    def maintenance(self, queryset=None):
        from apps.operations.models import Maintenance
        return self._in_departments(
            Maintenance.objects.all() if queryset is None else queryset,
            'vehicle', 'vehicle', 'vor_date', 'fix_date', open_end=True)

    def attendance(self, queryset=None):
        from apps.operations.models import DriverAttendance
        return self._in_departments(
            DriverAttendance.objects.all() if queryset is None else queryset, 'driver', 'driver', 'date')

    def leaves(self, queryset=None):
        from apps.drivers.models import DriverLeave
        return self._in_departments(
            DriverLeave.objects.all() if queryset is None else queryset,
            'driver', 'driver', 'start_date', 'end_date')

    def project_assignments(self, queryset=None):
        from apps.drivers.models import DriverProjectAssignment
        return self._in_departments(
            DriverProjectAssignment.objects.all() if queryset is None else queryset,
            'driver', 'driver', 'assigned_date', 'end_date', open_end=True)

    def pairings(self, queryset=None):
        from apps.fleet.models import TruckTrailerPairing
        return self._in_departments(
            TruckTrailerPairing.objects.all() if queryset is None else queryset,
            'vehicle', 'truck', 'paired_date', 'unpaired_date', open_end=True)

    def overrides(self, queryset=None):
        from apps.documents.models import ComplianceOverride
        return self._in_departments(
            ComplianceOverride.objects.all() if queryset is None else queryset, 'vehicle', 'truck', 'date')

    # ── Fleet / headcount membership for reports ─────────────────────────────
    def operational_vehicle_ids(self, start, end=None):
        return departments.operational_vehicle_ids(start, end, self.ids)

    def operational_driver_ids(self, start, end=None):
        return departments.operational_driver_ids(start, end, self.ids)

    def operational_days(self, kind, start, end):
        return departments.operational_days(kind, start, end, self.ids)
