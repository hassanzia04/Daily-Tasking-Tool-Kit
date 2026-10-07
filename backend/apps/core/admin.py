from django.contrib import admin
from .models import Calendar, Department, UserProfile


@admin.register(Calendar)
class CalendarAdmin(admin.ModelAdmin):
    list_display = ['date', 'month', 'quarter', 'year', 'quarter_label']
    list_filter = ['year', 'quarter']
    ordering = ['date']


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ['name', 'logs_operations', 'opal_only', 'is_default', 'is_active']
    list_filter = ['logs_operations', 'opal_only', 'is_active']
    search_fields = ['name']


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'role', 'all_departments']
    list_filter = ['role', 'all_departments']
    filter_horizontal = ['departments']
