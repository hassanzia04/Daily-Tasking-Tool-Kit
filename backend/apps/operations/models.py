from django.db import models, transaction
from django.db.models import Q


# ── Which trips were on the road on a day ─────────────────────────────────────
# Decided by the trip's dates, not its current status, so a past day still shows
# the trips that were running then after they have since been delivered.

def carried_into_q(day):
    """Loaded before `day` and not yet delivered by the start of it (delivered
    on `day` or later, or still loading/enroute)."""
    return Q(date__lt=day) & (Q(status__in=['loading', 'enroute']) | Q(offloading_date__gte=day))


def on_road_q(day):
    """Every trip running on `day`: loaded that day, or carried into it."""
    return Q(date=day) | carried_into_q(day)


def loaded_on_q(day):
    """Loaded on `day`, whatever its status is now — except trips also delivered
    that same day, which count as delivered instead."""
    return Q(date=day) & ~Q(status='delivery', offloading_date=day)


def generate_trip_no():
    from datetime import date
    year = date.today().year
    prefix = f"TRP-{year}-"
    # Used for blocking  two trips with same numbers to be saved.
    with transaction.atomic():
        last = Trip.objects.select_for_update().filter(
            trip_no__startswith=prefix).order_by('trip_no').last()
        if last:
            last_num = int(last.trip_no.split('-')[-1])
            return f"{prefix}{str(last_num + 1).zfill(4)}"
        return f"{prefix}0001"


def snapshot_route(trip, is_new, with_distance):
    """Revenue (and KMs) are fixed when a trip is delivered. Until then they
    follow the route's current price; once delivered, later edits to the route
    never change the trip. Changing the trip's route, or delivering it again
    after it went back to loading/enroute, takes a fresh snapshot."""
    if not trip.route_id:
        return
    delivered = trip.status == 'delivery'
    if not is_new:
        old = type(trip).objects.filter(pk=trip.pk).values('status', 'route_id').first() or {}
        if delivered and old.get('status') == 'delivery' and old.get('route_id') == trip.route_id:
            return
    trip.revenue = trip.route.revenue
    if with_distance:
        trip.distance = trip.route.estimated_distance if delivered else None


def generate_repair_id():
    from datetime import date
    year = date.today().year
    prefix = f"REP-{year}-"
    with transaction.atomic():
        last = Maintenance.objects.select_for_update().filter(
            repair_id__startswith=prefix).order_by('repair_id').last()
        if last:
            try:
                last_num = int(last.repair_id.split('-')[-1])
                return f"{prefix}{str(last_num + 1).zfill(4)}"
            except (ValueError, IndexError):
                pass
        return f"{prefix}0001"


class Trip(models.Model):
    STATUS_CHOICES = [
        ('enroute', 'Enroute'),
        ('loading', 'Loading'),
        ('delivery', 'Delivery'),
    ]

    trip_no = models.CharField(max_length=20, unique=True, editable=False)
    date = models.DateField()
    loading_date = models.DateField(
        null=True, blank=True, help_text='Date this trip first entered loading status')
    offloading_date = models.DateField(
        null=True, blank=True, help_text='Date the trip was marked as delivered')
    truck = models.ForeignKey(
        'fleet.Vehicle', on_delete=models.PROTECT,
        related_name='trips_as_truck', limit_choices_to={'type': 'truck'}
    )
    trailer = models.ForeignKey(
        'fleet.Vehicle', on_delete=models.PROTECT,
        related_name='trips_as_trailer', limit_choices_to={'type': 'trailer'},
        null=True, blank=True
    )
    driver = models.ForeignKey(
        'drivers.Driver', on_delete=models.PROTECT, related_name='trips')
    project = models.ForeignKey(
        'projects.Project', on_delete=models.PROTECT, related_name='trips')
    route = models.ForeignKey(
        'projects.Route', on_delete=models.PROTECT, related_name='trips')
    revenue = models.DecimalField(
        max_digits=10, decimal_places=2,
        help_text='Route revenue, fixed when the trip is delivered'
    )
    distance = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True,
        help_text='Route distance (km), fixed when the trip is delivered. '
                  'Blank on trips delivered before this was recorded — reports use the route distance.'
    )
    count = models.PositiveIntegerField(
        default=1,
        help_text='Number of trips completed (default 1; use >1 for short multi-run trips)'
    )
    job_no = models.CharField(max_length=50, blank=True, default='',
                              help_text='Customer/project job reference number')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    pairing_mismatch = models.BooleanField(default=False)
    assignment_mismatch = models.BooleanField(default=False)
    # Document problems when the trip was logged (warn mode, or let through by an override)
    compliance_warnings = models.JSONField(default=list, blank=True)
    compliance_override = models.OneToOneField(
        'documents.ComplianceOverride', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='trip')
    logged_by = models.ForeignKey(
        'auth.User', on_delete=models.PROTECT, related_name='trips_logged')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        if is_new:
            self.trip_no = generate_trip_no()
            if not self.loading_date:
                self.loading_date = self.date
            self._handle_pairing()
            self._check_assignment()
            # Safeguard for direct delivery loads and to mark the offloading date correctly
        if self.status == 'delivery' and not self.offloading_date:
            self.offloading_date = self.date
        snapshot_route(self, is_new, with_distance=True)
        super().save(*args, **kwargs)

    def _handle_pairing(self):
        from apps.fleet.models import TruckTrailerPairing
        from django.db import transaction
        if not self.trailer_id:
            self.pairing_mismatch = False
            return
        with transaction.atomic():
            # Lock the active pairing row for this truck to prevent concurrent writes
            active_pairing = TruckTrailerPairing.objects.select_for_update().filter(
                truck=self.truck, unpaired_date__isnull=True
            ).first()
            if active_pairing is None or active_pairing.trailer_id != self.trailer_id:
                self.pairing_mismatch = True
                if active_pairing:
                    active_pairing.unpaired_date = self.date
                    active_pairing.save()
                TruckTrailerPairing.objects.create(
                    truck=self.truck, trailer=self.trailer, paired_date=self.date
                )
            else:
                self.pairing_mismatch = False

    def _check_assignment(self):
        from apps.drivers.models import DriverProjectAssignment
        is_assigned = DriverProjectAssignment.objects.filter(
            driver=self.driver, project=self.project, end_date__isnull=True
        ).exists()
        self.assignment_mismatch = not is_assigned

    def __str__(self):
        return f"{self.trip_no} — {self.date}"

    class Meta:
        ordering = ['-date', 'trip_no']
        indexes = [
            models.Index(fields=['date'], name='trip_date_idx'),
            models.Index(fields=['offloading_date'], name='trip_offloading_idx'),
            models.Index(fields=['status'], name='trip_status_idx'),
        ]


class Workshop(models.Model):
    name = models.CharField(max_length=200, unique=True)
    location = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['name']


class Maintenance(models.Model):
    TYPE_CHOICES = [
        ('electrical', 'Electrical'),
        ('mechanical', 'Mechanical'),
        ('reefer', 'Reefer'),
        ('tires', 'Tires'),
        ('others', 'Others'),
    ]

    vehicle = models.ForeignKey(
        'fleet.Vehicle', on_delete=models.PROTECT, related_name='maintenance_records'
    )
    repair_id = models.CharField(max_length=50, unique=True, blank=True)
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    description = models.TextField()
    remarks = models.TextField(blank=True)
    workshop = models.ForeignKey(
        Workshop, on_delete=models.PROTECT,
        related_name='maintenance_records', null=True, blank=True
    )
    vor_date = models.DateField(help_text='Vehicle Off Road date')
    fix_date = models.DateField(
        null=True, blank=True, help_text='Leave blank if still in maintenance')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.repair_id:
            self.repair_id = generate_repair_id()
        super().save(*args, **kwargs)

    @property
    def is_active(self):
        return self.fix_date is None

    @property
    def days_in_maintenance(self):
        from datetime import date
        end = self.fix_date or date.today()
        return (end - self.vor_date).days + 1

    def __str__(self):
        status = 'Active' if self.is_active else 'Resolved'
        return f"{self.repair_id} — {self.vehicle.reg_no} [{status}]"

    class Meta:
        ordering = ['-vor_date']
        verbose_name_plural = 'Maintenance Records'


class DriverAttendance(models.Model):
    STATUS_CHOICES = [
        ('idle',         'Idle'),
        ('annual_leave', 'Annual Leave'),
        ('absent',       'Absent'),
        ('sick_leave',   'Sick Leave'),
        ('unfit',        'Unfit for Work'),
        ('night_duty',   'Night Duty'),
        ('shift_change', 'Shift Change'),
        ('training',     'Training'),
        ('resigned',     'Resigned'),
        ('terminated',   'Terminated'),
        ('other',        'Other'),
    ]

    driver = models.ForeignKey(
        'drivers.Driver', on_delete=models.PROTECT, related_name='attendance_records'
    )
    date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    remarks = models.TextField(blank=True)
    logged_by = models.ForeignKey(
        'auth.User', on_delete=models.PROTECT, related_name='attendance_logged'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['date', 'driver__full_name']
        unique_together = [('driver', 'date')]
        verbose_name_plural = 'Driver Attendance Records'
        indexes = [
            models.Index(fields=['date'], name='attendance_date_idx'),
            models.Index(fields=['status'], name='attendance_status_idx'),
        ]

    def __str__(self):
        return f"{self.driver.full_name} — {self.date} [{self.get_status_display()}]"


def generate_subcontractor_id():
    from datetime import date
    year = date.today().year
    prefix = f"SC-{year}-"
    with transaction.atomic():
        last = Subcontractor.objects.select_for_update().filter(
            subcontractor_id__startswith=prefix
        ).order_by('subcontractor_id').last()
        if last:
            try:
                last_num = int(last.subcontractor_id.split('-')[-1])
                return f"{prefix}{str(last_num + 1).zfill(4)}"
            except (ValueError, IndexError):
                pass
        return f"{prefix}0001"


def generate_subcon_trip_no():
    from datetime import date
    year = date.today().year
    prefix = f"SC-TRP-{year}-"
    with transaction.atomic():
        last = SubcontractorTrip.objects.select_for_update().filter(
            trip_no__startswith=prefix
        ).order_by('trip_no').last()
        if last:
            try:
                last_num = int(last.trip_no.split('-')[-1])
                return f"{prefix}{str(last_num + 1).zfill(4)}"
            except (ValueError, IndexError):
                pass
        return f"{prefix}0001"


class Subcontractor(models.Model):
    subcontractor_id = models.CharField(max_length=50, unique=True, blank=True)
    name = models.CharField(max_length=200, unique=True)
    onboarding_date = models.DateField()
    opal_certified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.subcontractor_id:
            self.subcontractor_id = generate_subcontractor_id()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.subcontractor_id} — {self.name}"

    class Meta:
        ordering = ['name']


class SubcontractorTrip(models.Model):
    STATUS_CHOICES = [
        ('enroute', 'Enroute'),
        ('loading', 'Loading'),
        ('delivery', 'Delivery'),
    ]

    trip_no = models.CharField(max_length=30, unique=True, editable=False)
    date = models.DateField()
    loading_date = models.DateField(
        null=True, blank=True, help_text='Date this trip first entered loading status')
    offloading_date = models.DateField(
        null=True, blank=True, help_text='Date the trip was marked as delivered')
    subcontractor = models.ForeignKey(
        Subcontractor, on_delete=models.PROTECT, related_name='trips'
    )
    # Subcontracted trips have no truck or driver of ours, so they carry the
    # department they were logged for — users only see their departments' trips
    department = models.ForeignKey(
        'core.Department', on_delete=models.PROTECT, related_name='subcon_trips'
    )
    project = models.ForeignKey(
        'projects.Project', on_delete=models.PROTECT, related_name='subcon_trips'
    )
    route = models.ForeignKey(
        'projects.Route', on_delete=models.PROTECT, related_name='subcon_trips'
    )
    revenue = models.DecimalField(
        max_digits=10, decimal_places=2,
        help_text='Route revenue, fixed when the trip is delivered'
    )
    count = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    logged_by = models.ForeignKey(
        'auth.User', on_delete=models.PROTECT, related_name='subcon_trips_logged'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        if not self.trip_no:
            self.trip_no = generate_subcon_trip_no()
            if not self.loading_date:
                self.loading_date = self.date
        if self.status == 'delivery' and not self.offloading_date:
            self.offloading_date = self.date
        snapshot_route(self, is_new, with_distance=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.trip_no} — {self.date}"

    class Meta:
        ordering = ['-date', 'trip_no']
        indexes = [
            models.Index(fields=['date'], name='subcontrip_date_idx'),
            models.Index(fields=['offloading_date'], name='subcontrip_offloading_idx'),
            models.Index(fields=['status'], name='subcontrip_status_idx'),
        ]
