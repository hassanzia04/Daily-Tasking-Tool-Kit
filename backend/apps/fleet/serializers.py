from rest_framework import serializers
from apps.core.departments import ensure_operational, serializer_user
from apps.core.serializers import validate_department
from .models import VehicleMake, VehicleConfig, VehicleSubType, Vehicle, TruckTrailerPairing

# This is for Python Objects to JSON (What JSS/React understand) and vice versa on API Calls


class VehicleMakeSerializer(serializers.ModelSerializer):
    class Meta:
        model = VehicleMake
        fields = '__all__'


class VehicleConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = VehicleConfig
        fields = '__all__'


class VehicleSubTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = VehicleSubType
        fields = '__all__'

# in case of foriegn keys have to add these extra serializers as read only to display the actual useful data and not the raw forgien IDs.


class VehicleSerializer(serializers.ModelSerializer):
    make_name = serializers.CharField(source='make.name', read_only=True)
    config_name = serializers.CharField(source='config.name', read_only=True)
    sub_type_name = serializers.CharField(
        source='sub_type.name', read_only=True)
    department_name = serializers.CharField(source='department.name', read_only=True)
    department_logs_operations = serializers.BooleanField(
        source='department.logs_operations', read_only=True)
    department_owner_details = serializers.BooleanField(
        source='department.owner_details', read_only=True)
    retired_by_name = serializers.CharField(source='retired_by.username', read_only=True, default=None)

    class Meta:
        model = Vehicle
        fields = '__all__'
        extra_kwargs = {'department': {'required': False}}
        # Changed only through the retire/reinstate actions (admins)
        read_only_fields = ['retired_on', 'retired_reason', 'retired_by']

    def validate(self, data):
        data = validate_department(self, data)
        return validate_owner_details(self.instance, data)


OWNER_FIELDS = ('owner_name', 'owner_phone')


def validate_owner_details(instance, data):
    """Owner/Driver and phone can only be filled in for departments that have
    owner details on. Values already stored stay when it is turned off."""
    for field in OWNER_FIELDS:
        if field in data:
            data[field] = (data[field] or '').strip()
    department = data.get('department') or (instance.department if instance else None)
    changed = [f for f in OWNER_FIELDS
               if data.get(f) and data[f] != getattr(instance, f, '')]
    if changed and department is not None and not department.owner_details:
        raise serializers.ValidationError({
            changed[0]: f'{department.name} does not record owner/driver details. '
                        'Turn it on in Masters → Departments first.'})
    return data


class TruckTrailerPairingSerializer(serializers.ModelSerializer):
    truck_reg = serializers.CharField(source='truck.reg_no', read_only=True)
    trailer_reg = serializers.CharField(
        source='trailer.reg_no', read_only=True)
    # is_active is not a database field but a calculated field based on if the end pairing date is null, so this method is used to get it.
    is_active = serializers.SerializerMethodField()

    class Meta:
        model = TruckTrailerPairing
        fields = '__all__'

    def get_is_active(self, obj):
        return obj.unpaired_date is None

    def validate(self, data):
        if self.instance is None or {'truck', 'trailer', 'paired_date'} & set(data):
            paired_date = data.get('paired_date') or self.instance.paired_date
            ensure_operational(data.get('truck') or self.instance.truck, paired_date, 'truck', serializer_user(self))
            ensure_operational(data.get('trailer') or self.instance.trailer, paired_date, 'trailer', serializer_user(self))
        return data
