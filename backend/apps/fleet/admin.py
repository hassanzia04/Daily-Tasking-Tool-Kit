from django.contrib import admin
from .models import VehicleMake, VehicleConfig, Vehicle, VehicleDepartmentAssignment, TruckTrailerPairing


# Decorators to register the tables and then the basic UI construction for Django admin for the data
@admin.register(VehicleMake)
class VehicleMakeAdmin(admin.ModelAdmin):
    list_display = ['name']
    search_fields = ['name']


@admin.register(VehicleConfig)
class VehicleConfigAdmin(admin.ModelAdmin):
    list_display = ['name', 'vehicle_type']
    list_filter = ['vehicle_type']


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ['reg_no', 'type', 'make',
                    'sub_type', 'config', 'year', 'opal_certified', 'department']
    list_filter = ['type', 'make', 'opal_certified', 'department', 'year']

    # Department changes go through the transfer action so the history stays complete
    def get_readonly_fields(self, request, obj=None):
        return ['department'] if obj else []
    search_fields = ['reg_no']
    ordering = ['reg_no']


@admin.register(TruckTrailerPairing)
class TruckTrailerPairingAdmin(admin.ModelAdmin):
    list_display = ['truck', 'trailer',
                    'paired_date', 'unpaired_date', 'is_active']
    list_filter = ['paired_date']
    search_fields = ['truck__reg_no', 'trailer__reg_no']
    ordering = ['-paired_date']

    def is_active(self, obj):
        return obj.unpaired_date is None
    is_active.boolean = True
    is_active.short_description = 'Active'


@admin.register(VehicleDepartmentAssignment)
class VehicleDepartmentAssignmentAdmin(admin.ModelAdmin):
    list_display = ['vehicle', 'department', 'start_date', 'end_date', 'transferred_by']
    list_filter = ['department']
    search_fields = ['vehicle__reg_no']
