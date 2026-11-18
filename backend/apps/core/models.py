from django.conf import settings
from django.db import models, transaction


class Department(models.Model):
    """Cost centre that owns drivers and vehicles. Only departments that log
    operations show up in trip logging, attendance, maintenance and reports —
    the rest are tracked for documents only."""
    name = models.CharField(max_length=100, unique=True)
    logs_operations = models.BooleanField(
        default=False,
        help_text='Drivers and vehicles appear in trips, attendance, maintenance and operations reports',
    )
    opal_only = models.BooleanField(
        default=False,
        help_text='Hold every driver and vehicle in this department to the OPAL document set',
    )
    preventive_maintenance = models.BooleanField(
        default=False,
        help_text="Trucks in this department appear in the preventive maintenance plan",
    )
    owner_details = models.BooleanField(
        default=False,
        help_text='Trucks and trailers record an Owner/Driver name and phone number (e.g. subcontracted vehicles)',
    )
    is_default = models.BooleanField(
        default=False,
        help_text='Used for new drivers/vehicles when no department is given (e.g. CSV uploads)',
    )
    alert_recipients = models.TextField(
        blank=True, default='',
        help_text='Comma-separated emails for this department\'s document expiry digest',
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    # Only one default department at a time
    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.is_default:
                Department.objects.filter(is_default=True).exclude(
                    pk=self.pk).update(is_default=False)
            super().save(*args, **kwargs)

    @classmethod
    def get_default(cls):
        return cls.objects.filter(is_default=True).first()

    def recipient_list(self):
        return [r.strip() for r in self.alert_recipients.split(',') if r.strip()]

    class Meta:
        ordering = ['name']


ROLE_CHOICES = [
    ('hod', 'HOD'),
    ('management', 'Management'),
    ('operations', 'Operations'),
    ('workshop', 'Outsourced Maintenance'),
]


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(
        max_length=20, choices=ROLE_CHOICES, default='operations')
    all_departments = models.BooleanField(
        default=True, help_text='Sees every department; otherwise only the ones listed')
    departments = models.ManyToManyField(
        Department, blank=True, related_name='users')
    # Outsourced Maintenance users only: the workshop whose trucks they service
    workshop = models.ForeignKey(
        'operations.Workshop', on_delete=models.PROTECT,
        null=True, blank=True, related_name='users')
    # Picked by HOD on the KPI report — only counts for users with every department
    kpi_access = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"


class ReportConfig(models.Model):
    """Singleton — always use ReportConfig.get()."""
    enabled = models.BooleanField(
        default=True,
        help_text='Whether the automated daily report cron job should send emails',
    )
    recipients = models.TextField(
        blank=True,
        default='',
        help_text='Comma-separated list of recipient email addresses',
    )
    send_hour = models.PositiveSmallIntegerField(
        default=7,
        help_text='Hour (0-23, server local time) to send the daily report',
    )
    send_minute = models.PositiveSmallIntegerField(
        default=0,
        help_text='Minute (0-59) to send the daily report',
    )
    # Sent by the worker's scheduler (apps/core/scheduler.py) — once per day
    last_sent_on = models.DateField(null=True, blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True, default='')

    # Document expiry digest — recipients are set per department
    digest_enabled = models.BooleanField(default=True)
    digest_hour = models.PositiveSmallIntegerField(default=10)
    digest_minute = models.PositiveSmallIntegerField(default=0)
    digest_last_sent_on = models.DateField(null=True, blank=True)
    digest_last_attempt_at = models.DateTimeField(null=True, blank=True)
    digest_last_error = models.TextField(blank=True, default='')

    # Maintenance plan service reminders — one email covering every department,
    # so only admins pick who gets it
    service_enabled = models.BooleanField(default=True)
    service_recipients = models.TextField(
        blank=True, default='', help_text='Comma-separated emails for service reminders')
    service_reminder_km = models.PositiveIntegerField(
        default=1000, help_text='Remind once when a truck is this close to its next service')
    service_hour = models.PositiveSmallIntegerField(default=6)
    service_minute = models.PositiveSmallIntegerField(default=0)
    service_last_sent_on = models.DateField(null=True, blank=True)
    service_last_attempt_at = models.DateTimeField(null=True, blank=True)
    service_last_error = models.TextField(blank=True, default='')

    class Meta:
        verbose_name = 'Report Configuration'

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def recipient_list(self):
        return [r.strip() for r in self.recipients.split(',') if r.strip()]

    def service_recipient_list(self):
        return [r.strip() for r in self.service_recipients.split(',') if r.strip()]


class Calendar(models.Model):
    date = models.DateField(primary_key=True)
    month = models.PositiveSmallIntegerField()
    quarter = models.PositiveSmallIntegerField()
    year = models.PositiveSmallIntegerField()
    quarter_label = models.CharField(max_length=10, help_text='e.g. Q1-2025')

    def __str__(self):
        return str(self.date)

    class Meta:
        ordering = ['date']
