from rest_framework import serializers
from apps.core.departments import ensure_operational, serializer_user
from apps.core.serializers import validate_department
from .models import Nationality, Driver, DriverProjectAssignment, DriverLeave


class NationalitySerializer(serializers.ModelSerializer):
    class Meta:
        model = Nationality
        fields = '__all__'


class DriverSerializer(serializers.ModelSerializer):
    nationality_name = serializers.CharField(source='nationality.name', read_only=True)
    nationality_category = serializers.CharField(source='nationality.category', read_only=True)
    age = serializers.IntegerField(read_only=True)
    department_name = serializers.CharField(source='department.name', read_only=True)
    department_logs_operations = serializers.BooleanField(
        source='department.logs_operations', read_only=True)
    retired_by_name = serializers.CharField(source='retired_by.username', read_only=True, default=None)

    class Meta:
        model = Driver
        fields = '__all__'
        extra_kwargs = {'department': {'required': False}}
        # Changed only through the retire/reinstate actions (admins)
        read_only_fields = ['retired_on', 'retired_reason', 'retired_by']

    def validate(self, data):
        from django.utils import timezone
        data = validate_department(self, data)
        instance = self.instance
        if instance and instance.status == 'on_leave':
            new_status = data.get('status', instance.status)
            if new_status != 'on_leave':
                today = timezone.localdate()
                has_active_leave = DriverLeave.objects.filter(
                    driver=instance,
                    start_date__lte=today,
                    end_date__gte=today,
                ).exists()
                if has_active_leave:
                    raise serializers.ValidationError(
                        {'status': 'Driver is on active leave. Amend the leave record first.'}
                    )
        return data


class DriverProjectAssignmentSerializer(serializers.ModelSerializer):
    driver_name = serializers.CharField(source='driver.full_name', read_only=True)
    project_name = serializers.CharField(source='project.name', read_only=True)
    is_active = serializers.SerializerMethodField()

    class Meta:
        model = DriverProjectAssignment
        fields = '__all__'

    def get_is_active(self, obj):
        return obj.end_date is None

    def validate(self, data):
        if self.instance is None or 'driver' in data or 'assigned_date' in data:
            driver = data.get('driver') or self.instance.driver
            on_date = data.get('assigned_date') or self.instance.assigned_date
            ensure_operational(driver, on_date, 'driver', serializer_user(self))
        return data


class DriverLeaveSerializer(serializers.ModelSerializer):
    driver_name = serializers.CharField(source='driver.full_name', read_only=True)

    class Meta:
        model = DriverLeave
        fields = '__all__'

    def validate(self, data):
        start_date = data.get('start_date') or (self.instance and self.instance.start_date)
        end_date   = data.get('end_date')   or (self.instance and self.instance.end_date)
        driver     = data.get('driver')     or (self.instance and self.instance.driver)

        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError('End date cannot be before start date.')

        if self.instance is None or 'driver' in data or 'start_date' in data:
            ensure_operational(driver, start_date, 'driver', serializer_user(self))

        if driver and start_date and end_date:
            from django.db.models import Q
            from apps.operations.models import Trip
            conflict = Trip.objects.filter(driver=driver).filter(
                Q(date__range=(start_date, end_date)) |
                Q(date__lt=start_date, status__in=['loading', 'enroute'])
            )
            if conflict.exists():
                trip = conflict.first()
                raise serializers.ValidationError(
                    f'{driver.full_name} has an active trip ({trip.trip_no}) during this leave period.'
                )

        return data
