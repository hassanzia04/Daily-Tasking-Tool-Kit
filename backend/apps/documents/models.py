from django.db import models

# Re-exported here because migrations reference apps.documents.models.PrivateStorage
from .storage import PrivateStorage

# OCI bucket when OCI_NAMESPACE is set, otherwise local disk — see storage.py
private_storage = PrivateStorage()


APPLIES_TO_CHOICES = [
    ('driver', 'Driver'),
    ('truck', 'Truck'),
    ('trailer', 'Trailer'),
]

EXPIRY_RULE_CHOICES = [
    ('printed', 'Printed on the document'),
    ('validity', 'Issue date + validity period'),
    ('none', 'No expiry'),
]


class DocumentType(models.Model):
    """Configurable — HOD adds or changes types from Masters → Document Types."""
    name = models.CharField(max_length=100)
    applies_to = models.CharField(max_length=10, choices=APPLIES_TO_CHOICES)
    opal_only = models.BooleanField(
        default=False, help_text='Only required for OPAL drivers/vehicles')
    mandatory = models.BooleanField(default=True)
    blocks_trips = models.BooleanField(
        default=True, help_text='An expired or missing document stops trips (phase 4)')
    warning_days = models.PositiveSmallIntegerField(
        default=30, help_text='Show as expiring this many days before expiry')
    expiry_rule = models.CharField(
        max_length=10, choices=EXPIRY_RULE_CHOICES, default='printed')
    validity_months = models.PositiveSmallIntegerField(
        null=True, blank=True,
        help_text='Validity period. Also used for printed-expiry types when a '
                  'document only says e.g. "valid one year from the date".')
    accepted_endorsements = models.TextField(
        blank=True, default='',
        help_text='Comma-separated card categories that satisfy this type, e.g. '
                  '"Heavy Vehicle - Articulated, Heavy Vehicle - Professional". '
                  'Blank = no endorsements on this document.')
    sides = models.PositiveSmallIntegerField(
        null=True, blank=True,
        help_text='Cards with a front and back: 2. Blank = any number of pages. '
                  'A document cannot be filed until every side is added.')
    ai_hints = models.TextField(
        blank=True, default='', help_text='How to recognise this document (for the AI reader)')
    sort_order = models.PositiveSmallIntegerField(default=100)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.get_applies_to_display()})"

    def sides_complete(self, parts):
        """A whole-page part holds the full document (e.g. front and back scanned on one
        sheet); otherwise every side needs its own cropped part."""
        if not self.sides or self.sides <= 1:
            return True
        return len(parts) >= self.sides or any(not p.get('box') for p in parts)

    def accepted_list(self):
        return [e.strip() for e in self.accepted_endorsements.split(',') if e.strip()]

    def accepts(self, endorsement_name):
        """Loose match so "Heavy Vehicle - Professional" == "heavy vehicle professional"."""
        def norm(text):
            return ''.join(ch for ch in text.lower() if ch.isalnum())
        name = norm(endorsement_name)
        return any(norm(a) and norm(a) in name for a in self.accepted_list())

    class Meta:
        ordering = ['applies_to', 'sort_order', 'name']
        unique_together = [('name', 'applies_to')]


SOURCE_STATUS_CHOICES = [
    ('queued', 'Queued'),
    ('processing', 'Reading'),
    ('review', 'Ready for review'),
    ('completed', 'Completed'),
    ('failed', 'Failed'),
]


class SourceFile(models.Model):
    """An upload as the team scanned it — one card, a bundle, or a whole folder
    merged. Kept untouched for audit; documents are cut out of it on confirm."""
    file = models.FileField(storage=private_storage, upload_to='sources/%Y/%m/')
    original_name = models.CharField(max_length=255)
    page_count = models.PositiveIntegerField(default=0)
    # [{page, blank, width, height}] — page images live under sources/<id>/
    pages = models.JSONField(default=list, blank=True)
    # Reader suggestions, editable in review: [{id, state, document_type, …}]
    suggestions = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=12, choices=SOURCE_STATUS_CHOICES, default='queued')
    error = models.TextField(blank=True, default='')
    ai_model = models.CharField(max_length=60, blank=True, default='')
    ai_input_tokens = models.PositiveIntegerField(default=0)
    ai_output_tokens = models.PositiveIntegerField(default=0)
    # Documents-only users see the uploads made for their department
    department = models.ForeignKey(
        'core.Department', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    uploaded_by = models.ForeignKey(
        'auth.User', on_delete=models.PROTECT, related_name='document_uploads')
    created_at = models.DateTimeField(auto_now_add=True)
    processing_started_at = models.DateTimeField(null=True, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.original_name} [{self.get_status_display()}]"

    class Meta:
        ordering = ['-created_at']


EXPIRY_SOURCE_CHOICES = [
    ('printed', 'Printed'),
    ('calculated', 'Calculated'),
    ('manual', 'Entered manually'),
    ('none', 'No expiry'),
]


class Document(models.Model):
    """One confirmed document for one driver or vehicle. Renewals add a new
    record; the previous one is kept as superseded history."""
    document_type = models.ForeignKey(
        DocumentType, on_delete=models.PROTECT, related_name='documents')
    driver = models.ForeignKey(
        'drivers.Driver', on_delete=models.PROTECT, null=True, blank=True, related_name='documents')
    vehicle = models.ForeignKey(
        'fleet.Vehicle', on_delete=models.PROTECT, null=True, blank=True, related_name='documents')
    number = models.CharField(max_length=100, blank=True, default='')
    issue_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    expiry_source = models.CharField(
        max_length=12, choices=EXPIRY_SOURCE_CHOICES, default='printed')
    file = models.FileField(storage=private_storage, upload_to='documents/%Y/%m/')
    source = models.ForeignKey(
        SourceFile, on_delete=models.SET_NULL, null=True, blank=True, related_name='documents')
    # [{page, box: [x0, y0, x1, y1] on a 0–1000 scale or [] for the full page, rotation}]
    parts = models.JSONField(default=list, blank=True)
    is_current = models.BooleanField(default=True)
    superseded_by = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    notes = models.TextField(blank=True, default='')
    created_by = models.ForeignKey(
        'auth.User', on_delete=models.PROTECT, related_name='documents_confirmed')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def asset(self):
        return self.driver or self.vehicle

    @property
    def asset_label(self):
        return self.driver.full_name if self.driver_id else self.vehicle.reg_no

    def __str__(self):
        return f"{self.asset_label} — {self.document_type.name}"

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(
                check=(models.Q(driver__isnull=False, vehicle__isnull=True) |
                       models.Q(driver__isnull=True, vehicle__isnull=False)),
                name='document_one_asset',
            ),
        ]
        indexes = [
            models.Index(fields=['is_current', 'expiry_date'], name='document_current_expiry_idx'),
        ]


class DocumentEndorsement(models.Model):
    """A category on a card with its own expiry — e.g. DDP "Heavy Vehicle - Professional"."""
    document = models.ForeignKey(
        Document, on_delete=models.CASCADE, related_name='endorsements')
    name = models.CharField(max_length=150)
    expiry_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"{self.name} ({self.expiry_date or 'no expiry'})"

    class Meta:
        ordering = ['name']


TRIP_CHECK_CHOICES = [
    ('off', 'Off'),
    ('warn', 'Warn only'),
    ('block', 'Block'),
]


class ComplianceSettings(models.Model):
    """Singleton — always use ComplianceSettings.get(). Starts on 'warn' so trips
    keep flowing while documents are being entered; HOD switches to 'block'."""
    trip_check = models.CharField(max_length=10, choices=TRIP_CHECK_CHOICES, default='warn')
    updated_by = models.ForeignKey(
        'auth.User', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    class Meta:
        verbose_name = 'Compliance settings'
        verbose_name_plural = 'Compliance settings'


OVERRIDE_STATUS_CHOICES = [
    ('pending', 'Waiting for HOD'),
    ('approved', 'Approved'),
    ('rejected', 'Rejected'),
    ('used', 'Used'),
]


class ComplianceOverride(models.Model):
    """HOD permission for ONE trip despite expired/missing documents — for this
    date, driver, truck and trailer only. Used up by the first trip it lets through."""
    date = models.DateField()
    driver = models.ForeignKey('drivers.Driver', on_delete=models.PROTECT, related_name='+')
    truck = models.ForeignKey('fleet.Vehicle', on_delete=models.PROTECT, related_name='+')
    trailer = models.ForeignKey(
        'fleet.Vehicle', on_delete=models.PROTECT, null=True, blank=True, related_name='+')
    project = models.ForeignKey(
        'projects.Project', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    issues = models.JSONField(default=list, help_text='Document problems at the time of the request')
    reason = models.TextField()
    status = models.CharField(max_length=10, choices=OVERRIDE_STATUS_CHOICES, default='pending')
    requested_by = models.ForeignKey('auth.User', on_delete=models.PROTECT, related_name='+')
    requested_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(
        'auth.User', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True, default='')

    def __str__(self):
        return f"{self.date} {self.truck.reg_no} / {self.driver.full_name} [{self.get_status_display()}]"

    class Meta:
        ordering = ['-requested_at']
