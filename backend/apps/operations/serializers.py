from rest_framework import serializers
from django.db.models import Q
from apps.core.departments import ensure_operational, serializer_user
from .models import Trip, Maintenance, Workshop, DriverAttendance, Subcontractor, SubcontractorTrip

# Operations serializers contain heavy validation because they are the single enforcement
# point for business rules — runs regardless of whether data comes from React, admin panel,
# or bulk imports. Other app serializers only translate data with no business logic needed.


class WorkshopSerializer(serializers.ModelSerializer):
    class Meta:
        model = Workshop
        fields = '__all__'


class TripSerializer(serializers.ModelSerializer):
    truck_reg = serializers.CharField(source='truck.reg_no', read_only=True)
    trailer_reg = serializers.SerializerMethodField()
    driver_name = serializers.CharField(
        source='driver.full_name', read_only=True)
    project_name = serializers.CharField(source='project.name', read_only=True)
    route_name = serializers.CharField(source='route.name', read_only=True)
    customer_name = serializers.CharField(
        source='project.customer.name', read_only=True)
    logged_by_username = serializers.CharField(
        source='logged_by.username', read_only=True)
    effective_revenue = serializers.SerializerMethodField()

    class Meta:
        model = Trip
        fields = '__all__'
        # Multiple read onlys (auto generated)
        read_only_fields = ['trip_no', 'revenue', 'distance',
                            'pairing_mismatch', 'assignment_mismatch', 'logged_by',
                            'compliance_warnings', 'compliance_override']

    def get_trailer_reg(self, obj):
        return obj.trailer.reg_no if obj.trailer else None
# Revenue calculation when trip is delivered

    def get_effective_revenue(self, obj):
        if obj.status == 'delivery':
            return float(obj.revenue) * obj.count
        return 0

# The beautiful safeguards # Data is already trip input coming in JSON format
    def validate(self, data):
        from datetime import date as today_date
        # Resolve values — fall back to existing instance for partial updates
        date = data.get('date') or (self.instance and self.instance.date)
        truck = data.get('truck') or (self.instance and self.instance.truck)
        trailer = data.get('trailer') or (
            self.instance and self.instance.trailer)
        driver = data.get('driver') or (self.instance and self.instance.driver)

        if not date:
            return data

        if date > today_date.today():
            raise serializers.ValidationError(
                {'date': 'Trip date cannot be in the future.'})

        # Offloading (delivery) date sanity: never in the future, never before loading.
        offloading_date = data.get('offloading_date')
        if offloading_date:
            if offloading_date > today_date.today():
                raise serializers.ValidationError(
                    {'offloading_date': 'Offloading date cannot be in the future.'})
            if offloading_date < date:
                raise serializers.ValidationError(
                    {'offloading_date': 'Offloading date cannot be before the loading date.'})

        instance_pk = self.instance.pk if self.instance else None

        # Documents-only departments never appear in trips. Only checked when the
        # trip is new or its date/people/vehicles change — status updates on an
        # existing trip are never blocked by a later transfer.
        if self.instance is None or {'date', 'driver', 'truck', 'trailer'} & set(data):
            ensure_operational(driver, date, 'driver', serializer_user(self))
            ensure_operational(truck, date, 'truck', serializer_user(self))
            ensure_operational(trailer, date, 'trailer', serializer_user(self))

        if driver:
            from apps.drivers.models import DriverLeave
            on_leave = DriverLeave.objects.filter(
                driver=driver, start_date__lte=date, end_date__gte=date
            )
            if on_leave.exists():
                raise serializers.ValidationError(
                    {'driver': f'{driver.full_name} is on annual leave on {date}.'}
                )

        if truck:
            # Same truck on another trip the same day
            dup = Trip.objects.filter(
                date=date, truck=truck).exclude(pk=instance_pk)
            if dup.exists():
                # Allow if every existing trip on this date is delivered — truck is back at base
                if dup.exclude(status='delivery').exists():
                    raise serializers.ValidationError(
                        {'truck': f'{truck.reg_no} is already on a trip on {date}.'}
                    )
            # Truck in maintenance on that date
            in_maint = Maintenance.objects.filter(
                vehicle=truck, vor_date__lte=date
            ).filter(Q(fix_date__isnull=True) | Q(fix_date__gte=date))
            if in_maint.exists():
                raise serializers.ValidationError(
                    {'truck': f'{truck.reg_no} is in maintenance on {date}.'}
                )

        if trailer:
            # Same trailer on another trip the same day
            dup = Trip.objects.filter(
                date=date, trailer=trailer).exclude(pk=instance_pk)
            if dup.exists():
                if dup.exclude(status='delivery').exists():
                    raise serializers.ValidationError(
                        {'trailer': f'{trailer.reg_no} is already on a trip on {date}.'}
                    )
            # Trailer in maintenance on that date
            in_maint = Maintenance.objects.filter(
                vehicle=trailer, vor_date__lte=date
            ).filter(Q(fix_date__isnull=True) | Q(fix_date__gte=date))
            if in_maint.exists():
                raise serializers.ValidationError(
                    {'trailer': f'{trailer.reg_no} is in maintenance on {date}.'}
                )

        # Driver/vehicle documents — re-checked only when who/what/when changes,
        # so status updates on a running trip are never blocked by a later expiry
        if self.instance is None or {'date', 'driver', 'truck', 'trailer', 'project'} & set(data):
            self._check_documents(
                date, driver, truck,
                data['trailer'] if 'trailer' in data else (self.instance and self.instance.trailer),
                data.get('project') or (self.instance and self.instance.project),
            )

        return data

    def _check_documents(self, date, driver, truck, trailer, project):
        from apps.core.access import is_hod
        from apps.documents import trip_check

        mode = trip_check.mode()
        if mode == 'off' or not (driver and truck):
            return
        issues = trip_check.trip_issues(date, driver, truck, trailer, project)
        self._compliance = {'issues': issues, 'override': None, 'hod_reason': ''}
        if not issues or mode == 'warn':
            return

        request = self.context.get('request')
        user = request.user if request else None
        reason = str(self.initial_data.get('override_reason') or '').strip()
        if reason and user and is_hod(user):
            self._compliance['hod_reason'] = reason          # HOD overrides while logging
            return
        override = trip_check.find_override(date, driver, truck, trailer)
        if override:
            self._compliance['override'] = override
            return
        raise serializers.ValidationError({
            'compliance': [trip_check.describe(i) for i in issues],
            'compliance_issues': issues,
            'compliance_can_override': bool(user and is_hod(user)),
        })

    def _apply_compliance(self, validated_data):
        """Record what was checked; turn an approved override (or HOD's reason) into a used one."""
        from django.utils import timezone
        from apps.documents.models import ComplianceOverride

        result = getattr(self, '_compliance', None)
        if result is None:
            return
        validated_data['compliance_warnings'] = result['issues']
        request = self.context.get('request')
        if result['hod_reason']:
            user = request.user
            validated_data['compliance_override'] = ComplianceOverride.objects.create(
                date=validated_data.get('date') or self.instance.date,
                driver=validated_data.get('driver') or self.instance.driver,
                truck=validated_data.get('truck') or self.instance.truck,
                trailer=validated_data.get('trailer') if self.instance is None or 'trailer' in validated_data
                else self.instance.trailer,
                project=validated_data.get('project') or (self.instance and self.instance.project),
                issues=result['issues'], reason=result['hod_reason'], status='used',
                requested_by=user, decided_by=user, decided_at=timezone.now(),
            )
        elif result['override']:
            override = ComplianceOverride.objects.select_for_update().get(pk=result['override'].pk)
            if override.status != 'approved':
                raise serializers.ValidationError({'compliance': ['That HOD override was already used.']})
            override.status = 'used'
            override.save(update_fields=['status'])
            validated_data['compliance_override'] = override

    def create(self, validated_data):
        from django.db import transaction
        with transaction.atomic():
            self._apply_compliance(validated_data)
            return super().create(validated_data)

    def update(self, instance, validated_data):
        from django.db import transaction
        with transaction.atomic():
            self._apply_compliance(validated_data)
            return super().update(instance, validated_data)


class MaintenanceSerializer(serializers.ModelSerializer):
    vehicle_reg = serializers.CharField(
        source='vehicle.reg_no', read_only=True)
    vehicle_type = serializers.CharField(source='vehicle.type', read_only=True)
    workshop_name = serializers.CharField(
        source='workshop.name', read_only=True, allow_null=True, default=None)
    is_active = serializers.SerializerMethodField()
    days_in_maintenance = serializers.SerializerMethodField()

    def get_is_active(self, obj):
        return obj.fix_date is None

    def get_days_in_maintenance(self, obj):
        from datetime import date
        end = obj.fix_date or date.today()
        return (end - obj.vor_date).days + 1

    class Meta:
        model = Maintenance
        fields = '__all__'
        read_only_fields = ['repair_id']

    def validate(self, data):
        from datetime import date as today_date
        vehicle = data.get('vehicle') or (
            self.instance and self.instance.vehicle)
        vor_date = data.get('vor_date') or (
            self.instance and self.instance.vor_date)
        fix_date = data.get('fix_date')

        if vor_date and vor_date > today_date.today():
            raise serializers.ValidationError(
                {'vor_date': 'VOR date cannot be in the future.'})
        if fix_date and fix_date > today_date.today():
            raise serializers.ValidationError(
                {'fix_date': 'Fix date cannot be in the future.'})

        if not vehicle or not vor_date:
            return data

        if self.instance is None or {'vehicle', 'vor_date'} & set(data):
            ensure_operational(vehicle, vor_date, 'vehicle', serializer_user(self))

        instance_pk = self.instance.pk if self.instance else None

        # Range-overlap check: maintenance [vor_date, fix_date or ∞] vs trip [date, offloading_date or ∞].
        # Two ranges overlap when: trip_start <= maint_end AND trip_end >= maint_start.
        #
        # trip_end >= vor_date:
        #   offloading_date >= vor_date  (delivered trip whose end falls inside or after maintenance start)
        #   offloading_date is null       (trip still active — treat as open-ended)
        trip_end_ok = Q(offloading_date__gte=vor_date) | Q(offloading_date__isnull=True)

        if fix_date:
            # trip_start <= fix_date
            conflict_q = trip_end_ok & Q(date__lte=fix_date)
        else:
            # Open-ended maintenance: any trip whose end falls on or after vor_date conflicts
            conflict_q = trip_end_ok

        if vehicle.type == 'truck':
            trip_conflict = Trip.objects.filter(Q(truck=vehicle) & conflict_q)
        else:
            trip_conflict = Trip.objects.filter(Q(trailer=vehicle) & conflict_q)

        if trip_conflict.exists():
            trip = trip_conflict.first()
            trip_start = trip.date.strftime('%d %b %Y')
            trip_end = trip.offloading_date.strftime('%d %b %Y') if trip.offloading_date else 'ongoing'
            maint_end = fix_date.strftime('%d %b %Y') if fix_date else 'no end date'
            raise serializers.ValidationError(
                {'vehicle': (
                    f'{vehicle.reg_no} has trip {trip.trip_no} running from {trip_start} to {trip_end}, '
                    f'which overlaps with the maintenance period ({vor_date.strftime("%d %b %Y")} — {maint_end}). '
                    f'Maintenance cannot be logged while the vehicle is on a trip.'
                )}
            )

        # Vehicle already in maintenance on the VOR date
        overlap = Maintenance.objects.filter(
            vehicle=vehicle, vor_date__lte=vor_date
        ).filter(
            Q(fix_date__isnull=True) | Q(fix_date__gte=vor_date)
        ).exclude(pk=instance_pk)

        if overlap.exists():
            raise serializers.ValidationError(
                {'vehicle': f'{vehicle.reg_no} is already in maintenance on {vor_date}.'}
            )

        return data


class DriverAttendanceSerializer(serializers.ModelSerializer):
    driver_name = serializers.CharField(
        source='driver.full_name', read_only=True)
    status_display = serializers.CharField(
        source='get_status_display', read_only=True)

    class Meta:
        model = DriverAttendance
        fields = '__all__'
        read_only_fields = ['logged_by']

    def validate(self, data):
        if self.instance is None or {'driver', 'date'} & set(data):
            ensure_operational(
                data.get('driver') or self.instance.driver,
                data.get('date') or self.instance.date,
                'driver',
                serializer_user(self),
            )
        return data


class SubcontractorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subcontractor
        fields = '__all__'
        read_only_fields = ['subcontractor_id']


class SubcontractorTripSerializer(serializers.ModelSerializer):
    subcontractor_name = serializers.CharField(
        source='subcontractor.name', read_only=True)
    department_name = serializers.CharField(source='department.name', read_only=True)
    project_name = serializers.CharField(source='project.name', read_only=True)
    route_name = serializers.CharField(source='route.name', read_only=True)
    customer_name = serializers.CharField(
        source='project.customer.name', read_only=True)
    effective_revenue = serializers.SerializerMethodField()

    class Meta:
        model = SubcontractorTrip
        fields = '__all__'
        read_only_fields = ['trip_no', 'revenue', 'logged_by']
        extra_kwargs = {'department': {'required': False}}

    def get_effective_revenue(self, obj):
        if obj.status == 'delivery':
            return float(obj.revenue) * obj.count
        return 0

    def _validate_department(self, data):
        """Logged for one of the user's departments that runs operations. Left
        blank, it is filled in when the user has exactly one such department
        (or the default department is one of theirs)."""
        from apps.core.access import scoped_department_ids
        from apps.core.models import Department
        user = serializer_user(self)
        ids = scoped_department_ids(user) if user else None
        allowed = Department.objects.filter(logs_operations=True, is_active=True)
        if ids is not None:
            allowed = allowed.filter(id__in=ids)
        department = data.get('department')
        if department is None:
            if self.instance is not None:
                return
            options = list(allowed[:2])
            default = Department.get_default()
            if len(options) == 1:
                department = options[0]
            elif default and allowed.filter(pk=default.pk).exists():
                department = default
            else:
                raise serializers.ValidationError({'department': 'Pick the department this trip is for.'})
            data['department'] = department
        elif not allowed.filter(pk=department.pk).exists():
            raise serializers.ValidationError(
                {'department': 'Pick one of your departments that log operations.'})

    def validate(self, data):
        from datetime import date as today_date
        self._validate_department(data)
        date = data.get('date') or (self.instance and self.instance.date)
        if not date:
            return data
        if date > today_date.today():
            raise serializers.ValidationError(
                {'date': 'Trip date cannot be in the future.'})
        offloading_date = data.get('offloading_date')
        if offloading_date:
            if offloading_date > today_date.today():
                raise serializers.ValidationError(
                    {'offloading_date': 'Offloading date cannot be in the future.'})
            if offloading_date < date:
                raise serializers.ValidationError(
                    {'offloading_date': 'Offloading date cannot be before the loading date.'})
        return data
