from rest_framework.permissions import BasePermission, IsAuthenticated, SAFE_METHODS

from .access import (
    can_edit, can_access_operations, can_access_preventive, can_manage_kpis, can_view_kpis,
    is_hod, is_workshop,
)


class NotWorkshop(BasePermission):
    """Outsourced Maintenance users only get the preventive maintenance plan."""
    message = 'Your account only has access to the maintenance plan.'

    def has_permission(self, request, view):
        return not is_workshop(request.user)


class RoleWriteAccess(BasePermission):
    """Default for every viewset: Management can read but never write, and
    Outsourced Maintenance users get nothing outside the maintenance plan."""
    message = 'Your role has read-only access.'

    def has_permission(self, request, view):
        if is_workshop(request.user):
            self.message = NotWorkshop.message
            return False
        return request.method in SAFE_METHODS or can_edit(request.user)


class OperationsAccess(BasePermission):
    """Trips, attendance, maintenance, projects and reports — hidden from users
    whose departments are document-tracking only."""
    message = 'Your departments do not include operations.'

    def has_permission(self, request, view):
        return can_access_operations(request.user)


class PreventiveAccess(BasePermission):
    """Preventive maintenance plan: departments that run it, or a workshop user."""
    message = 'None of your departments run the preventive maintenance plan.'

    def has_permission(self, request, view):
        return can_access_preventive(request.user)


class KpiAccess(BasePermission):
    """KPI report: HOD and the users HOD picked, all departments only."""
    message = 'The KPI report is only open to the users HOD has picked.'

    def has_permission(self, request, view):
        return can_view_kpis(request.user)


class KpiManageAccess(BasePermission):
    """KPI targets and who sees the report: HOD only."""
    message = 'Only HOD can change KPI targets or who sees the report.'

    def has_permission(self, request, view):
        return can_manage_kpis(request.user)


class HODWriteAccess(BasePermission):
    """Anyone can read; only HOD (or superuser) can change."""
    message = 'Only HOD can change this.'

    def has_permission(self, request, view):
        if is_workshop(request.user):
            return False
        return request.method in SAFE_METHODS or is_hod(request.user)


class SuperuserOnly(BasePermission):
    """Admins — the users who see the Admin page."""
    message = 'Only an admin can do this.'

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_superuser)


# Viewsets that belong to operations (trips, attendance, maintenance, projects…)
OPERATIONS_PERMISSIONS = [IsAuthenticated, RoleWriteAccess, OperationsAccess]
