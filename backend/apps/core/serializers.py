from rest_framework import serializers

from .access import default_department_for, in_scope
from .models import Department


class DepartmentSerializer(serializers.ModelSerializer):
    driver_count = serializers.IntegerField(read_only=True)
    vehicle_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Department
        fields = '__all__'


class TransferSerializer(serializers.Serializer):
    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.filter(is_active=True))
    date = serializers.DateField()
    remarks = serializers.CharField(required=False, allow_blank=True, default='')


class RetireSerializer(serializers.Serializer):
    date = serializers.DateField()
    reason = serializers.CharField(required=False, allow_blank=True, default='', max_length=200)


# Works for both VehicleDepartmentAssignment and DriverDepartmentAssignment
class DepartmentAssignmentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    department = serializers.IntegerField(source='department_id')
    department_name = serializers.CharField(source='department.name')
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    transferred_by = serializers.CharField(
        source='transferred_by.username', default=None)
    remarks = serializers.CharField()
    created_at = serializers.DateTimeField()


def validate_department(serializer, data):
    """Shared by Driver and Vehicle serializers.

    New records: fall back to the user's default department, and refuse
    departments outside the user's scope. Existing records: the department only
    changes through the transfer action so the history stays complete.
    """
    request = serializer.context.get('request')
    user = request.user if request else None
    department = data.get('department')

    if serializer.instance is not None:
        if department is not None and department.id != serializer.instance.department_id:
            raise serializers.ValidationError({
                'department': 'Use Transfer to move between departments — it keeps the history.'
            })
        return data

    if department is None:
        department = default_department_for(user) if user else Department.get_default()
        if department is None:
            raise serializers.ValidationError({'department': 'Department is required.'})
        data['department'] = department
    if user and not in_scope(user, department):
        raise serializers.ValidationError(
            {'department': f'You do not have access to {department.name}.'})
    if not department.is_active:
        raise serializers.ValidationError(
            {'department': f'{department.name} is inactive.'})
    return data
