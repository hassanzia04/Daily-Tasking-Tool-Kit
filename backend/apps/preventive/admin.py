from django.contrib import admin

from .models import (
    OdometerReading, OneOffJob, OneOffJobStatus, PreventiveSettings, ServicePlan,
    ServiceRecord, ServiceTask, TelematicsReading, TelematicsUnit, TruckSettings,
)


class ServiceTaskInline(admin.TabularInline):
    model = ServiceTask
    extra = 0


@admin.register(ServicePlan)
class ServicePlanAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'first_service_km', 'interval_km']
    inlines = [ServiceTaskInline]


@admin.register(ServiceRecord)
class ServiceRecordAdmin(admin.ModelAdmin):
    list_display = ['vehicle', 'milestone_km', 'service_date', 'odometer_km', 'workshop', 'updated_by']
    list_filter = ['workshop']
    search_fields = ['vehicle__reg_no']


@admin.register(OdometerReading)
class OdometerReadingAdmin(admin.ModelAdmin):
    list_display = ['vehicle', 'reading_date', 'odometer_km', 'entered_by']
    search_fields = ['vehicle__reg_no']


@admin.register(TruckSettings)
class TruckSettingsAdmin(admin.ModelAdmin):
    list_display = ['vehicle', 'workshop', 'use_telematics']
    list_filter = ['workshop', 'use_telematics']


@admin.register(TelematicsUnit)
class TelematicsUnitAdmin(admin.ModelAdmin):
    list_display = ['vehicle', 'provider', 'external_id', 'external_name', 'last_trip_at']
    search_fields = ['vehicle__reg_no', 'external_name']


@admin.register(TelematicsReading)
class TelematicsReadingAdmin(admin.ModelAdmin):
    list_display = ['vehicle', 'provider', 'unit_id', 'reading_date', 'odometer_km']
    search_fields = ['vehicle__reg_no']


admin.site.register(OneOffJob)
admin.site.register(OneOffJobStatus)
admin.site.register(PreventiveSettings)
