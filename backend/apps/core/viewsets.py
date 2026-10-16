from collections import Counter

from django.db.models import F, ProtectedError
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .access import in_scope, scope_queryset
from .departments import reinstate_asset, retire_asset, transfer_department
from .models import Department
from .permissions import SuperuserOnly
from .serializers import DepartmentAssignmentSerializer, RetireSerializer, TransferSerializer


class DepartmentScopedMixin:
    """Drivers and vehicles: department scoping, filters, transfers and history.

    Query params:
      ?operational=true  only departments that log operations (trip/attendance/maintenance dropdowns)
      ?department=<id>   one department
      ?retired=true/false  only retired / only in service (default: both)
    """

    def scope_by_department(self, queryset):
        queryset = scope_queryset(queryset, self.request.user)
        params = self.request.query_params
        if params.get('operational') in ('true', '1'):
            queryset = queryset.filter(department__logs_operations=True, retired_on__isnull=True)
        retired = params.get('retired')
        if retired in ('true', '1'):
            queryset = queryset.filter(retired_on__isnull=False)
        elif retired in ('false', '0'):
            queryset = queryset.filter(retired_on__isnull=True)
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

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated, SuperuserOnly])
    def retire(self, request, pk=None):
        asset = self.get_object()
        ser = RetireSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        asset = retire_asset(asset, ser.validated_data['date'], user=request.user,
                             reason=ser.validated_data['reason'])
        return Response(self.get_serializer(asset).data)

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated, SuperuserOnly])
    def reinstate(self, request, pk=None):
        asset = self.get_object()
        ser = RetireSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        asset = reinstate_asset(asset, ser.validated_data['date'], user=request.user)
        return Response(self.get_serializer(asset).data)

    def destroy(self, request, *args, **kwargs):
        asset = self.get_object()
        try:
            asset.delete()
        except ProtectedError as exc:
            return Response({'error': delete_blocked_message(asset, exc, request.user)}, status=400)
        return Response(status=204)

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


def delete_blocked_message(asset, exc, user):
    """Why a delete was refused, e.g. "154 HK can't be deleted: it has 3 documents and 12 trips."""
    label = getattr(asset, 'reg_no', None) or asset.full_name
    counts = Counter()
    for obj in exc.protected_objects:
        meta = obj._meta
        counts[(str(meta.verbose_name), str(meta.verbose_name_plural))] += 1
    parts = [f'{n} {plural if n > 1 else single}' for (single, plural), n in
             sorted(counts.items(), key=lambda kv: -kv[1])]
    listed = ', '.join(parts[:-1]) + (' and ' if len(parts) > 1 else '') + parts[-1] if parts else 'records'
    advice = ('Retire it instead to keep its history.' if user.is_superuser
              else 'Ask an admin to retire it instead, so its history is kept.')
    return f"{label} can't be deleted: it has {listed}. {advice}"
