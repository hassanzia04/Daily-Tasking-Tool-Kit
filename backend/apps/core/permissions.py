from rest_framework.permissions import BasePermission, IsAuthenticated, SAFE_METHODS

from .access import can_edit, can_access_operations, is_hod


class RoleWriteAccess(BasePermission):
    """Default for every viewset: Management can read but never write."""
    message = 'Your role has read-only access.'

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or can_edit(request.user)


class OperationsAccess(BasePermission):
    """Trips, attendance, maintenance, projects and reports — hidden from users
    whose departments are document-tracking only."""
    message = 'Your departments do not include operations.'

    def has_permission(self, request, view):
        return can_access_operations(request.user)


class HODWriteAccess(BasePermission):
    """Anyone can read; only HOD (or superuser) can change."""
    message = 'Only HOD can change this.'

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or is_hod(request.user)


# Viewsets that belong to operations (trips, attendance, maintenance, projects…)
OPERATIONS_PERMISSIONS = [IsAuthenticated, RoleWriteAccess, OperationsAccess]
