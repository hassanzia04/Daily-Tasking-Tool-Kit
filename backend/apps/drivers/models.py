from django.db import models, transaction


class Nationality(models.Model):
    CATEGORY_CHOICES = [
        ('local', 'Local'),
        ('expat', 'Expat'),
    ]

    name = models.CharField(max_length=100, unique=True)
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES)

    def __str__(self):
        return f"{self.name} ({self.get_category_display()})"

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Nationalities'


class Driver(models.Model):
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('on_leave', 'Annual Leave'),
    ]

    civil_id = models.CharField(max_length=50, unique=True)
    full_name = models.CharField(max_length=200)
    date_of_birth = models.DateField()
    nationality = models.ForeignKey(
        Nationality, on_delete=models.PROTECT, related_name='drivers')
    date_of_hire = models.DateField()
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='active')
    opal_certified = models.BooleanField(default=False)
    # Current department — history lives in DriverDepartmentAssignment.
    # Change it through the transfer action, never directly.
    department = models.ForeignKey(
        'core.Department', on_delete=models.PROTECT, related_name='drivers')
    # Retired (sold, scrapped, left): set by an admin through the retire action.
    # Records stay; from this date it is out of operations, compliance and plans.
    retired_on = models.DateField(null=True, blank=True)
    retired_reason = models.CharField(max_length=255, blank=True, default='')
    retired_by = models.ForeignKey(
        'auth.User', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.full_name} ({self.civil_id})"

    # Same as Vehicle: first assignment has no start date so backdated trips still count
    def save(self, *args, **kwargs):
        is_new = self.pk is None
        with transaction.atomic():
            super().save(*args, **kwargs)
            if is_new:
                DriverDepartmentAssignment.objects.create(
                    driver=self, department_id=self.department_id)


    # Used for calculating age from DOB
    @property
    def age(self):
        from datetime import date
        today = date.today()
        dob = self.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    class Meta:
        ordering = ['full_name']


class DriverLeave(models.Model):
    driver = models.ForeignKey(
        Driver, on_delete=models.PROTECT, related_name='leaves')
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        from datetime import date
        with transaction.atomic():
            super().save(*args, **kwargs)
            today = date.today()
            if self.start_date <= today <= self.end_date:
                Driver.objects.filter(pk=self.driver_id).update(status='on_leave')

    def delete(self, *args, **kwargs):
        from datetime import date
        driver_id = self.driver_id
        with transaction.atomic():
            super().delete(*args, **kwargs)
            today = date.today()
            still_on_leave = DriverLeave.objects.filter(
                driver_id=driver_id,
                start_date__lte=today,
                end_date__gte=today,
            ).exists()
            if not still_on_leave:
                Driver.objects.filter(pk=driver_id, status='on_leave').update(status='active')

    def __str__(self):
        return f"{self.driver.full_name} — {self.start_date} to {self.end_date}"

    class Meta:
        ordering = ['-start_date']


class DriverProjectAssignment(models.Model):
    driver = models.ForeignKey(
        Driver, on_delete=models.PROTECT, related_name='project_assignments')
    project = models.ForeignKey(
        'projects.Project', on_delete=models.PROTECT, related_name='driver_assignments')
    assigned_date = models.DateField()
    end_date = models.DateField(
        null=True, blank=True, help_text='Leave blank if assignment is still active')

    def __str__(self):
        status = 'Active' if self.end_date is None else 'Closed'
        return f"{self.driver.full_name} → {self.project.name} [{status}]"

    class Meta:
        ordering = ['-assigned_date']


class DriverDepartmentAssignment(models.Model):
    driver = models.ForeignKey(
        Driver, on_delete=models.CASCADE, related_name='department_assignments')
    department = models.ForeignKey(
        'core.Department', on_delete=models.PROTECT, related_name='driver_assignments')
    start_date = models.DateField(
        null=True, blank=True, help_text='Blank = since before department tracking began')
    end_date = models.DateField(
        null=True, blank=True, help_text='Blank = current department')
    transferred_by = models.ForeignKey(
        'auth.User', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    remarks = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        status = 'Current' if self.end_date is None else 'Closed'
        return f"{self.driver.full_name} → {self.department.name} [{status}]"

    class Meta:
        ordering = ['-created_at']
