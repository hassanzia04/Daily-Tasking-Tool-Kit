from rest_framework import serializers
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

    class Meta:
        model = Vehicle
        fields = '__all__'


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
