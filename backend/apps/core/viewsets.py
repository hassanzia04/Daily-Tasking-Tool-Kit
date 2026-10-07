from django.db.models import F
from rest_framework.decorators import action
from rest_framework.response import Response

from .access import in_scope, scope_queryset
from .departments import transfer_department
from .models import Department
from .serializers import DepartmentAssignmentSerializer, TransferSerializer


class DepartmentScopedMixin:
    """Drivers and vehicles: department scoping, filters, transfers and history.

    Query params:
      ?operational=true  only departments that log operations (trip/attendance/maintenance dropdowns)
      ?department=<id>   one department
    """

    def scope_by_department(self, queryset):
        queryset = scope_queryset(queryset, self.request.user)
        params = self.request.query_params
        if params.get('operational') in ('true', '1'):
            queryset = queryset.filter(department__logs_operations=True)
        if params.get('department'):
            queryset = queryset.filter(department_id=params['department'])
        return queryset

    @action(detail=True, methods=['post'])
    def transfer(self, request, pk=None):
        asset = self.get_object()
        ser = TransferSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        department = ser.validated_data['department']
        if not in_scope(request.user, department):
            return Response(
                {'department': [f'You do not have access to {department.name}.']}, status=400)
        transfer_department(
            asset, department, ser.validated_data['date'],
            user=request.user, remarks=ser.validated_data['remarks'],
        )
        return Response(self.get_serializer(asset).data)

    @action(detail=True, methods=['get'], url_path='department-history')
    def department_history(self, request, pk=None):
        asset = self.get_object()
        rows = asset.department_assignments.select_related(
            'department', 'transferred_by'
        ).order_by(F('start_date').asc(nulls_first=True))
        return Response(DepartmentAssignmentSerializer(rows, many=True).data)


def resolve_department_name(row, index, errors):
    """CSV bulk upload: turn a 'department' name into an id. Blank = user's default."""
    name = str(row.get('department', '') or '').strip()
    if not name:
        row.pop('department', None)
        return True
    dept = Department.objects.filter(name__iexact=name).first()
    if dept is None:
        errors.append({'row': index + 1, 'message': f'Department "{name}" not found'})
        return False
    row['department'] = dept.id
    return True
