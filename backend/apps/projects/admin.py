from django.contrib import admin
from .models import Customer, Project, Route


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ['name', 'onboarding_date']
    search_fields = ['name']


class RouteInline(admin.TabularInline):
    model = Route
    extra = 1


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ['name', 'customer', 'opal_requirement', 'kickoff_date', 'end_date', 'contract_value']
    list_filter = ['customer', 'opal_requirement']
    search_fields = ['name', 'customer__name']
    inlines = [RouteInline]


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ['name', 'project', 'estimated_distance', 'revenue']
    list_filter = ['project']
    search_fields = ['name', 'project__name']
