from datetime import date

from rest_framework import serializers

from apps.core.access import is_workshop, user_workshop_id
from apps.fleet.models import VehicleMake

from .models import (
    OdometerReading, OneOffJob, PreventiveSettings, ServicePlan, ServiceRecord,
    ServiceTask, milestone_label,
)
from .plan import PlanBook, pm_trucks


def _user(serializer):
    request = serializer.context.get('request')
    return request.user if request else None


def _check_truck(serializer, vehicle):
    user = _user(serializer)
    if user is not None and not pm_trucks(user).filter(id=vehicle.id).exists():
        raise serializers.ValidationError(
            {'vehicle': f'{vehicle.reg_no} is not in your preventive maintenance plan.'})


def _username(user):
    if user is None:
        return None
    return f'{user.first_name} {user.last_name}'.strip() or user.username


class ServiceRecordSerializer(serializers.ModelSerializer):
    vehicle_reg = serializers.CharField(source='vehicle.reg_no', read_only=True)
    label = serializers.CharField(read_only=True)
    workshop_name = serializers.CharField(source='workshop.name', read_only=True, default=None)
    created_by_name = serializers.SerializerMethodField()
    updated_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ServiceRecord
        fields = '__all__'
        read_only_fields = ['created_by', 'updated_by', 'created_at', 'updated_at']
        validators = []   # duplicate milestones are caught in validate() with a clearer message

    def get_created_by_name(self, obj):
        return _username(obj.created_by)

    def get_updated_by_name(self, obj):
        return _username(obj.updated_by)

    def validate_tasks_done(self, value):
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise serializers.ValidationError('Expected a list of task names.')
        return [v.strip() for v in value if v.strip()]

    def validate(self, data):
        instance = self.instance
        vehicle = data.get('vehicle') or (instance and instance.vehicle)
        if instance is not None and 'vehicle' in data and data['vehicle'] != instance.vehicle:
            raise serializers.ValidationError({'vehicle': 'A service cannot move to another truck.'})
        _check_truck(self, vehicle)

        milestone = data.get('milestone_km', instance.milestone_km if instance else None)
        service_date = data.get('service_date') or (instance and instance.service_date)
        km = data.get('odometer_km', instance.odometer_km if instance else None)
        if service_date and service_date > date.today():
            raise serializers.ValidationError({'service_date': 'Service date cannot be in the future.'})
        if not km:
            raise serializers.ValidationError({'odometer_km': 'Enter the dashboard km.'})

        others = ServiceRecord.objects.filter(vehicle=vehicle)
        if instance is not None:
            others = others.exclude(pk=instance.pk)
        if others.filter(milestone_km=milestone).exists():
            raise serializers.ValidationError({
                'milestone_km': f'{milestone_label(milestone)} is already recorded for '
                                f'{vehicle.reg_no} — edit that entry instead.'})

        # Services must run in order: an earlier milestone can't have more km or a later date
        plan = PlanBook().for_vehicle(vehicle)
        target = plan.target_km(milestone) if plan else milestone
        for other in others:
            other_target = plan.target_km(other.milestone_km) if plan else other.milestone_km
            if other_target < target and (other.odometer_km > km or other.service_date > service_date):
                raise serializers.ValidationError({
                    'odometer_km': f'{other.label} was done at {other.odometer_km:,} km on '
                                   f'{other.service_date:%d.%m.%Y} — this {milestone_label(milestone)} '
                                   f'must come after it.'})
            if other_target > target and (other.odometer_km < km or other.service_date < service_date):
                raise serializers.ValidationError({
                    'odometer_km': f'{other.label} was done at {other.odometer_km:,} km on '
                                   f'{other.service_date:%d.%m.%Y} — this {milestone_label(milestone)} '
                                   f'must come before it.'})

        # Outsourced Maintenance users always record their own workshop
        user = _user(self)
        if user is not None and is_workshop(user):
            data['workshop_id'] = user_workshop_id(user)
            data.pop('workshop', None)
        return data


class OdometerReadingSerializer(serializers.ModelSerializer):
    vehicle_reg = serializers.CharField(source='vehicle.reg_no', read_only=True)
    entered_by_name = serializers.SerializerMethodField()

    class Meta:
        model = OdometerReading
        fields = '__all__'
        read_only_fields = ['entered_by', 'created_at']

    def get_entered_by_name(self, obj):
        return _username(obj.entered_by)

    def validate(self, data):
        vehicle = data['vehicle']
        _check_truck(self, vehicle)
        day, km = data['reading_date'], data['odometer_km']
        if day > date.today():
            raise serializers.ValidationError({'reading_date': 'Reading date cannot be in the future.'})
        if not km:
            raise serializers.ValidationError({'odometer_km': 'Enter the dashboard km.'})
        services = ServiceRecord.objects.filter(vehicle=vehicle)
        before = services.filter(service_date__lte=day, odometer_km__gt=km).order_by('-odometer_km').first()
        if before:
            raise serializers.ValidationError({
                'odometer_km': f'{before.label} on {before.service_date:%d.%m.%Y} was already at '
                               f'{before.odometer_km:,} km — check the reading.'})
        after = services.filter(service_date__gt=day, odometer_km__lt=km).order_by('odometer_km').first()
        if after:
            raise serializers.ValidationError({
                'odometer_km': f'{after.label} on {after.service_date:%d.%m.%Y} was at only '
                               f'{after.odometer_km:,} km — check the reading or its date.'})
        return data


class ServiceTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceTask
        fields = ['id', 'name', 'at_km', 'repeat']


class ServicePlanSerializer(serializers.ModelSerializer):
    make = serializers.PrimaryKeyRelatedField(
        queryset=VehicleMake.objects.filter(vehicle_type='truck'), allow_null=True, required=False)
    make_name = serializers.CharField(source='make.name', read_only=True, default=None)
    tasks = ServiceTaskSerializer(many=True, required=False)
    truck_count = serializers.SerializerMethodField()

    class Meta:
        model = ServicePlan
        fields = ['id', 'make', 'make_name', 'first_service_km', 'interval_km', 'notes',
                  'tasks', 'truck_count', 'updated_at']

    def get_truck_count(self, obj):
        trucks = pm_trucks(_user(self))
        if obj.make_id:
            return trucks.filter(make_id=obj.make_id).count()
        return trucks.exclude(make__service_plan__isnull=False).count()

    def validate(self, data):
        make = data.get('make', self.instance.make if self.instance else None)
        clash = ServicePlan.objects.filter(make=make)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError({
                'make': f'{make.name} already has a plan.' if make else 'There is already a default plan.'})
        interval = data.get('interval_km', self.instance.interval_km if self.instance else 20000)
        if not interval or interval < 1000:
            raise serializers.ValidationError({'interval_km': 'Service interval must be at least 1,000 km.'})
        first = data.get('first_service_km', self.instance.first_service_km if self.instance else None)
        if first is not None and first >= interval:
            raise serializers.ValidationError(
                {'first_service_km': 'The free service must come before the first regular service.'})
        for task in data.get('tasks', []):
            if not task.get('at_km'):
                raise serializers.ValidationError({'tasks': f'Set the km for "{task.get("name")}".'})
        return data

    def _save_tasks(self, plan, tasks):
        plan.tasks.all().delete()
        ServiceTask.objects.bulk_create(ServiceTask(plan=plan, **t) for t in tasks)

    def create(self, validated_data):
        tasks = validated_data.pop('tasks', [])
        plan = super().create(validated_data)
        self._save_tasks(plan, tasks)
        return plan

    def update(self, instance, validated_data):
        tasks = validated_data.pop('tasks', None)
        plan = super().update(instance, validated_data)
        if tasks is not None:
            self._save_tasks(plan, tasks)
        return plan


class OneOffJobSerializer(serializers.ModelSerializer):
    done_count = serializers.SerializerMethodField()

    class Meta:
        model = OneOffJob
        fields = ['id', 'name', 'description', 'is_active', 'created_at', 'done_count']

    def get_done_count(self, obj):
        return obj.statuses.filter(done=True, vehicle__in=pm_trucks(_user(self))).count()


class JobStatusInput(serializers.Serializer):
    job = serializers.PrimaryKeyRelatedField(queryset=OneOffJob.objects.all())
    vehicle = serializers.IntegerField()
    done = serializers.BooleanField()
    done_date = serializers.DateField(required=False, allow_null=True)
    remarks = serializers.CharField(required=False, allow_blank=True, default='', max_length=255)

    def validate_done_date(self, value):
        if value and value > date.today():
            raise serializers.ValidationError('Date cannot be in the future.')
        return value


class TruckSettingsInput(serializers.Serializer):
    workshop = serializers.IntegerField(required=False, allow_null=True)
    comments = serializers.CharField(required=False, allow_blank=True)
    use_telematics = serializers.BooleanField(required=False)


class PreventiveSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PreventiveSettings
        fields = ['due_soon_km', 'sync_enabled', 'sync_hour', 'last_sync_on', 'last_sync_at',
                  'last_sync_result', 'last_sync_error', 'last_sync_unmatched', 'sync_requested_at']
        read_only_fields = ['last_sync_on', 'last_sync_at', 'last_sync_result', 'last_sync_error',
                            'last_sync_unmatched', 'sync_requested_at']

    def validate_sync_hour(self, value):
        if value > 23:
            raise serializers.ValidationError('Hour must be 0-23.')
        return value
