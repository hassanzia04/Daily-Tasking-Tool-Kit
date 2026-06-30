from django.contrib import admin
from .models import Calendar


@admin.register(Calendar)
class CalendarAdmin(admin.ModelAdmin):
    list_display = ['date', 'month', 'quarter', 'year', 'quarter_label']
    list_filter = ['year', 'quarter']
    ordering = ['date']
