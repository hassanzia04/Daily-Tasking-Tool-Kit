from django.db import models, transaction


# All classes use this
VEHICLE_TYPE_CHOICES = [
    ('truck', 'Truck'),
    ('trailer', 'Trailer'),
]


class VehicleMake(models.Model):
    name = models.CharField(max_length=100)
    # below is to ensure that make belongs to a particular vehicle type, same true for the rest of the columns since trailer.truck are the main types.
    vehicle_type = models.CharField(
        max_length=10, choices=VEHICLE_TYPE_CHOICES, default='truck')
# below returns human readable data for admin panel.

    def __str__(self):
        return f"{self.name} ({self.get_vehicle_type_display()})"

#  Meta enforces sort order and prevents duplicate makes per vehicle type true for all the following

    class Meta:
        ordering = ['vehicle_type', 'name']
        unique_together = ['name', 'vehicle_type']

# Configuration is for axles for both trucks trailers


class VehicleConfig(models.Model):
    name = models.CharField(max_length=100)
    vehicle_type = models.CharField(
        max_length=10, choices=VEHICLE_TYPE_CHOICES)

    def __str__(self):
        return f"{self.name} ({self.get_vehicle_type_display()})"

    class Meta:
        ordering = ['vehicle_type', 'name']
        unique_together = ['name', 'vehicle_type']

# subtype is for both trucks and trialers type like reefers, box trailers etc


class VehicleSubType(models.Model):
    name = models.CharField(max_length=100)
    vehicle_type = models.CharField(
        max_length=10, choices=VEHICLE_TYPE_CHOICES)

    def __str__(self):
        return f"{self.name} ({self.get_vehicle_type_display()})"

    class Meta:
        ordering = ['vehicle_type', 'name']
        unique_together = ['name', 'vehicle_type']


# this is the main dimension table for vehicles
# Subtype delet protection is off because it is an optional field.
# Releated name creates a backwards shortcut from the parent table to all its related child records, without needing a new query.

class Vehicle(models.Model):
    reg_no = models.CharField(max_length=50, unique=True)
    make = models.ForeignKey(
        VehicleMake, on_delete=models.PROTECT, related_name='vehicles')
    type = models.CharField(max_length=10, choices=VEHICLE_TYPE_CHOICES)
    sub_type = models.ForeignKey(
        VehicleSubType, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='vehicles'
    )
    config = models.ForeignKey(
        VehicleConfig, on_delete=models.PROTECT, related_name='vehicles')
    year = models.PositiveIntegerField(
        help_text='Manufacturing year, e.g. 2009')
    opal_certified = models.BooleanField(default=False)
    # Current department — history lives in VehicleDepartmentAssignment.
    # Change it through the transfer action, never directly.
    department = models.ForeignKey(
        'core.Department', on_delete=models.PROTECT, related_name='vehicles')
    # Owner of the vehicle (e.g. a subcontractor) — only used in departments with
    # owner_details on. "Driver" is part of the title, not a link to Drivers.
    owner_name = models.CharField(max_length=150, blank=True, default='')
    owner_phone = models.CharField(max_length=30, blank=True, default='')
    # Retired (sold, scrapped, left): set by an admin through the retire action.
    # Records stay; from this date it is out of operations, compliance and plans.
    retired_on = models.DateField(null=True, blank=True)
    retired_reason = models.CharField(max_length=255, blank=True, default='')
    retired_by = models.ForeignKey(
        'auth.User', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.reg_no} ({self.get_type_display()})"

    # Open the first department assignment with no start date, so trips logged
    # for dates before the vehicle was added still count for its department
    def save(self, *args, **kwargs):
        is_new = self.pk is None
        with transaction.atomic():
            super().save(*args, **kwargs)
            if is_new:
                VehicleDepartmentAssignment.objects.create(
                    vehicle=self, department_id=self.department_id)

    class Meta:
        ordering = ['reg_no']


class VehicleDepartmentAssignment(models.Model):
    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.CASCADE, related_name='department_assignments')
    department = models.ForeignKey(
        'core.Department', on_delete=models.PROTECT, related_name='vehicle_assignments')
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
        return f"{self.vehicle.reg_no} → {self.department.name} [{status}]"

    class Meta:
        ordering = ['-created_at']


class TruckTrailerPairing(models.Model):
    truck = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name='truck_pairings',
        limit_choices_to={'type': 'truck'}
    )
    trailer = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name='trailer_pairings',
        limit_choices_to={'type': 'trailer'}
    )
    paired_date = models.DateField()
    unpaired_date = models.DateField(null=True, blank=True)
# TruckTrailerPairing — links a truck and trailer together by their IDs. Active pairing has no unpaired_date. History is never deleted, just closed by filling in unpaired_date.

    def __str__(self):
        status = 'Active' if self.unpaired_date is None else 'Closed'
        return f"{self.truck.reg_no} + {self.trailer.reg_no} [{status}]"

    class Meta:
        ordering = ['-paired_date']
