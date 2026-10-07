from django.contrib import admin
from .models import Nationality, Driver, DriverDepartmentAssignment, DriverProjectAssignment


@admin.register(Nationality)
class NationalityAdmin(admin.ModelAdmin):
    list_display = ['name', 'category']
    list_filter = ['category']
    search_fields = ['name']


@admin.register(Driver)
class DriverAdmin(admin.ModelAdmin):
    list_display = ['full_name', 'civil_id', 'nationality', 'status', 'opal_certified', 'department', 'date_of_hire']
    list_filter = ['status', 'nationality__category', 'opal_certified', 'department']

    # Department changes go through the transfer action so the history stays complete
    def get_readonly_fields(self, request, obj=None):
        return ['department'] if obj else []
    search_fields = ['full_name', 'civil_id']
    ordering = ['full_name']


@admin.register(DriverProjectAssignment)
class DriverProjectAssignmentAdmin(admin.ModelAdmin):
    list_display = ['driver', 'project', 'assigned_date', 'end_date', 'is_active']
    list_filter = ['project', 'assigned_date']
    search_fields = ['driver__full_name', 'project__name']
    ordering = ['-assigned_date']

    def is_active(self, obj):
        return obj.end_date is None
    is_active.boolean = True
    is_active.short_description = 'Active'


@admin.register(DriverDepartmentAssignment)
class DriverDepartmentAssignmentAdmin(admin.ModelAdmin):
    list_display = ['driver', 'department', 'start_date', 'end_date', 'transferred_by']
    list_filter = ['department']
    search_fields = ['driver__full_name']
