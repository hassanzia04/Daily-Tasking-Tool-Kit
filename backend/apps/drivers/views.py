from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.core.permissions import OPERATIONS_PERMISSIONS
from apps.core.scoping import Scope
from apps.core.viewsets import DepartmentScopedMixin, resolve_department_name
from .models import Nationality, Driver, DriverProjectAssignment, DriverLeave
from .serializers import NationalitySerializer, DriverSerializer, DriverProjectAssignmentSerializer, DriverLeaveSerializer


class NationalityViewSet(viewsets.ModelViewSet):
    queryset = Nationality.objects.all()
    serializer_class = NationalitySerializer
# Below bulk upload option for nationalities

    @action(detail=False, methods=['post'])
    def bulk(self, request):
        rows = request.data
        if not isinstance(rows, list):
            return Response({'error': 'Expected a list'}, status=400)
        created = 0
        errors = []
        for i, row in enumerate(rows):
            ser = NationalitySerializer(data=row)
            if ser.is_valid():
                ser.save()
                created += 1
            else:
                errors.append({'row': i + 1, 'message': str(ser.errors)})
        return Response({'created': created, 'errors': errors})


class DriverViewSet(DepartmentScopedMixin, viewsets.ModelViewSet):
    queryset = Driver.objects.select_related('nationality', 'department').all()
    serializer_class = DriverSerializer
# below filtering using the status of the drivers.

    def get_queryset(self):
        from django.utils import timezone
        today = timezone.localdate()
        on_leave_ids = DriverLeave.objects.filter(
            start_date__lte=today, end_date__gte=today
        ).values_list('driver_id', flat=True)
        Driver.objects.filter(pk__in=on_leave_ids).exclude(
            status='on_leave').update(status='on_leave')
        Driver.objects.filter(status='on_leave').exclude(
            pk__in=on_leave_ids).update(status='active')

        queryset = self.scope_by_department(super().get_queryset())
        status = self.request.query_params.get('status')
        if status:
            queryset = queryset.filter(status=status)
        return queryset
# Below bulk upload option for drivers

    @action(detail=False, methods=['post'])
    def bulk(self, request):
        rows = request.data
        if not isinstance(rows, list):
            return Response({'error': 'Expected a list'}, status=400)
        created = 0
        errors = []
        for i, row in enumerate(rows):
            row = dict(row)
            nat_name = row.get('nationality', '')
            if nat_name:
                try:
                    nat = Nationality.objects.get(name__iexact=nat_name)
                    row['nationality'] = nat.id
                except Nationality.DoesNotExist:
                    errors.append(
                        {'row': i + 1, 'message': f'Nationality "{nat_name}" not found'})
                    continue
            if not resolve_department_name(row, i, errors):
                continue
            # opal_certified: accept true/false string
            if 'opal_certified' in row:
                row['opal_certified'] = str(
                    row['opal_certified']).lower() in ('true', '1', 'yes')
            ser = DriverSerializer(data=row, context={'request': request})
            if ser.is_valid():
                ser.save()
                created += 1
            else:
                errors.append({'row': i + 1, 'message': str(ser.errors)})
        return Response({'created': created, 'errors': errors})


class DriverLeaveViewSet(viewsets.ModelViewSet):
    queryset = DriverLeave.objects.select_related('driver').all()
    serializer_class = DriverLeaveSerializer
    permission_classes = OPERATIONS_PERMISSIONS

    def get_queryset(self):
        queryset = Scope(self.request.user).leaves(super().get_queryset())
        driver_id = self.request.query_params.get('driver')
        if driver_id:
            queryset = queryset.filter(driver_id=driver_id)
        return queryset


class DriverProjectAssignmentViewSet(viewsets.ModelViewSet):
    queryset = DriverProjectAssignment.objects.select_related(
        'driver', 'project').all()
    serializer_class = DriverProjectAssignmentSerializer
    permission_classes = OPERATIONS_PERMISSIONS
# filters active assignments by driver — used for trip assignment mismatch validation in the trip saving logic, can be useful for analytics report in future.

    def get_queryset(self):
        queryset = Scope(self.request.user).project_assignments(super().get_queryset())
        if self.request.query_params.get('active_only'):
            queryset = queryset.filter(end_date__isnull=True)
        driver_id = self.request.query_params.get('driver')
        if driver_id:
            queryset = queryset.filter(driver_id=driver_id)
        return queryset
