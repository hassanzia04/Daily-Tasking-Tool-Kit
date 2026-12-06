"""Preventive maintenance plan.

Trucks in departments with the plan switched on are serviced at fixed km
milestones set per make (1st free service, then every 20,000 km …). A truck's
current km is estimated from the last dashboard km we know (a service entry or a
manual reading) plus the km the IVMS has logged since — the IVMS odometer
itself is never shown, because it drifts from the dashboard by thousands of km.
"""
from django.conf import settings
from django.db import models

FIRST_SERVICE = 0   # milestone_km of the 1st free service


def milestone_label(milestone_km):
    if milestone_km == FIRST_SERVICE:
        return '1st Free Service'
    if milestone_km % 1000 == 0:
        return f'{milestone_km // 1000}K Service'
    return f'{milestone_km:,} km Service'


class PreventiveSettings(models.Model):
    """Singleton — always use PreventiveSettings.get()."""
    due_soon_km = models.PositiveIntegerField(
        default=3000, help_text='Flag a service as due soon this many km before it is due')
    sync_enabled = models.BooleanField(
        default=True, help_text='Refresh truck km from the IVMS providers once a day')
    sync_hour = models.PositiveSmallIntegerField(
        default=5, help_text='Hour of the day (Oman time) for the daily km refresh')
    last_sync_on = models.DateField(null=True, blank=True)
    last_sync_attempt_at = models.DateTimeField(null=True, blank=True)
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_sync_result = models.TextField(blank=True, default='')
    last_sync_error = models.TextField(blank=True, default='')
    # IVMS vehicles that matched no truck at the last refresh: [{provider, id, name}]
    last_sync_unmatched = models.JSONField(default=list, blank=True)
    # "Refresh now" from the UI — the worker picks it up within a minute
    sync_requested_at = models.DateTimeField(null=True, blank=True)

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return 'Preventive maintenance settings'


class ServicePlan(models.Model):
    """Service rules for one truck make. The plan with no make is the default
    for makes that don't have their own."""
    make = models.OneToOneField(
        'fleet.VehicleMake', on_delete=models.CASCADE,
        null=True, blank=True, related_name='service_plan',
        help_text='Blank = default plan for makes without their own')
    first_service_km = models.PositiveIntegerField(
        null=True, blank=True, help_text='1st free service at this km. Blank = no free service')
    interval_km = models.PositiveIntegerField(
        default=20000, help_text='Regular service every this many km (20K, 40K, 60K …)')
    notes = models.TextField(blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.make.name if self.make else 'Default'} plan"

    def milestones(self, up_to_km):
        """Milestones in order, through the first one past up_to_km."""
        out = []
        if self.first_service_km:
            out.append(FIRST_SERVICE)
        if self.interval_km:
            km = self.interval_km
            while True:
                out.append(km)
                if km > up_to_km:
                    break
                km += self.interval_km
        return out

    def target_km(self, milestone_km):
        """Odometer km a milestone is due at."""
        if milestone_km == FIRST_SERVICE:
            return self.first_service_km or 0
        return milestone_km

    class Meta:
        ordering = ['make__name']


class ServiceTask(models.Model):
    """Extra work done at some services, e.g. hub greasing at 100K."""
    plan = models.ForeignKey(ServicePlan, on_delete=models.CASCADE, related_name='tasks')
    name = models.CharField(max_length=100)
    at_km = models.PositiveIntegerField(help_text='e.g. 100000')
    repeat = models.BooleanField(
        default=True, help_text='Every at_km (100K, 200K …); off = only at that km')

    def applies_to(self, milestone_km):
        if milestone_km == FIRST_SERVICE or not self.at_km:
            return False
        if self.repeat:
            return milestone_km % self.at_km == 0
        return milestone_km == self.at_km

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['at_km', 'name']


class TruckSettings(models.Model):
    """Per-truck plan details: the workshop that services it and the plan comments."""
    vehicle = models.OneToOneField(
        'fleet.Vehicle', on_delete=models.CASCADE, related_name='pm_settings')
    workshop = models.ForeignKey(
        'operations.Workshop', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='pm_trucks',
        help_text='Outsourced Maintenance users of this workshop see and service this truck')
    comments = models.TextField(blank=True, default='')
    use_telematics = models.BooleanField(
        default=True, help_text='Add the km logged by the IVMS. Off = manual readings only')
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    def __str__(self):
        return f"{self.vehicle.reg_no} plan settings"


TELEMATICS_PROVIDERS = [
    ('mix', 'MiX Telematics'),
    ('cuetrans', 'CueTrans IVMS'),
]


class TelematicsUnit(models.Model):
    """The IVMS unit currently linked to a truck (matched by registration)."""
    vehicle = models.OneToOneField(
        'fleet.Vehicle', on_delete=models.CASCADE, related_name='telematics_unit')
    provider = models.CharField(max_length=20, choices=TELEMATICS_PROVIDERS)
    external_id = models.CharField(max_length=64)
    external_name = models.CharField(max_length=200, blank=True, default='')
    last_odometer_km = models.DecimalField(max_digits=10, decimal_places=1, null=True, blank=True)
    last_trip_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.vehicle.reg_no} - {self.get_provider_display()} {self.external_id}"

    class Meta:
        unique_together = ['provider', 'external_id']


class TelematicsReading(models.Model):
    """IVMS odometer at the end of a day (its last trip on or before that day).
    Only differences between two readings of the same unit are ever used."""
    vehicle = models.ForeignKey(
        'fleet.Vehicle', on_delete=models.CASCADE, related_name='telematics_readings')
    provider = models.CharField(max_length=20, choices=TELEMATICS_PROVIDERS)
    unit_id = models.CharField(max_length=64)
    reading_date = models.DateField()
    odometer_km = models.DecimalField(max_digits=10, decimal_places=1)
    recorded_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ['vehicle', 'provider', 'unit_id', 'reading_date']
        indexes = [models.Index(fields=['vehicle', 'reading_date'])]
        ordering = ['-reading_date']


class TelematicsBackfill(models.Model):
    """Trip history windows already fetched, so a refresh never asks twice."""
    provider = models.CharField(max_length=20, choices=TELEMATICS_PROVIDERS)
    from_date = models.DateField()
    up_to = models.DateField()
    fetched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['provider', 'up_to']


class OdometerReading(models.Model):
    """Dashboard km entered by hand — the estimate counts from here on."""
    vehicle = models.ForeignKey(
        'fleet.Vehicle', on_delete=models.CASCADE, related_name='odometer_readings')
    reading_date = models.DateField()
    odometer_km = models.PositiveIntegerField()
    note = models.CharField(max_length=255, blank=True, default='')
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.vehicle.reg_no} {self.odometer_km} km on {self.reading_date}"

    class Meta:
        ordering = ['-reading_date', '-created_at']


class ServiceRecord(models.Model):
    """One preventive service done (a Date/KM pair in the tracking sheet)."""
    vehicle = models.ForeignKey(
        'fleet.Vehicle', on_delete=models.PROTECT, related_name='service_records')
    milestone_km = models.PositiveIntegerField(
        help_text='0 = 1st free service; otherwise the plan km, e.g. 20000, 40000')
    service_date = models.DateField()
    odometer_km = models.PositiveIntegerField(help_text='Dashboard km when serviced')
    workshop = models.ForeignKey(
        'operations.Workshop', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='service_records')
    tasks_done = models.JSONField(
        default=list, blank=True, help_text='Names of extra tasks done, e.g. ["Hub Greasing"]')
    remarks = models.TextField(blank=True, default='')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def label(self):
        return milestone_label(self.milestone_km)

    def __str__(self):
        return f"{self.vehicle.reg_no} {self.label}"

    class Meta:
        ordering = ['vehicle__reg_no', 'service_date']
        constraints = [
            models.UniqueConstraint(fields=['vehicle', 'milestone_km'], name='unique_service_milestone'),
        ]


class ServiceReminderSent(models.Model):
    """A truck was reminded about this service — the reminder goes out once;
    after that only the daily overdue warning repeats."""
    vehicle = models.ForeignKey(
        'fleet.Vehicle', on_delete=models.CASCADE, related_name='service_reminders')
    milestone_km = models.PositiveIntegerField()
    sent_on = models.DateField()

    class Meta:
        unique_together = ['vehicle', 'milestone_km']


class OneOffJob(models.Model):
    """Fleet-wide job done once per truck, e.g. Cruise Control Deactivation."""
    name = models.CharField(max_length=150, unique=True)
    description = models.TextField(blank=True, default='')
    is_active = models.BooleanField(default=True, help_text='Inactive jobs are hidden from the plan')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['created_at', 'name']


class OneOffJobStatus(models.Model):
    job = models.ForeignKey(OneOffJob, on_delete=models.CASCADE, related_name='statuses')
    vehicle = models.ForeignKey(
        'fleet.Vehicle', on_delete=models.CASCADE, related_name='one_off_jobs')
    done = models.BooleanField(default=False)
    done_date = models.DateField(null=True, blank=True)
    remarks = models.CharField(max_length=255, blank=True, default='')
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ['job', 'vehicle']
