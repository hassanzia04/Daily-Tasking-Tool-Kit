from django.contrib import admin
from .models import Trip, Maintenance, Workshop


@admin.register(Workshop)
class WorkshopAdmin(admin.ModelAdmin):
    list_display = ['name', 'location']
    search_fields = ['name', 'location']


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = [
        'trip_no', 'date', 'truck', 'trailer', 'driver',
        'project', 'route', 'revenue', 'status',
        'pairing_mismatch', 'assignment_mismatch'
    ]
    list_filter = ['status', 'date', 'project', 'pairing_mismatch', 'assignment_mismatch']
    search_fields = ['trip_no', 'truck__reg_no', 'driver__full_name', 'project__name']
    ordering = ['-date']
    date_hierarchy = 'date'
    readonly_fields = ['trip_no', 'pairing_mismatch', 'assignment_mismatch', 'created_at', 'updated_at']


@admin.register(Maintenance)
class MaintenanceAdmin(admin.ModelAdmin):
    list_display = ['repair_id', 'vehicle', 'type', 'workshop', 'vor_date', 'fix_date', 'is_active']
    list_filter = ['type', 'workshop', 'vor_date']
    search_fields = ['repair_id', 'vehicle__reg_no']
    ordering = ['-vor_date']

    def is_active(self, obj):
        return obj.is_active
    is_active.boolean = True
    is_active.short_description = 'In Maintenance'
