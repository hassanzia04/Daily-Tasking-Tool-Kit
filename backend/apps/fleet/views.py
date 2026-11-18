from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.core.permissions import OPERATIONS_PERMISSIONS
from apps.core.scoping import Scope
from apps.core.viewsets import DepartmentScopedMixin, resolve_department_name
from .models import VehicleMake, VehicleConfig, VehicleSubType, Vehicle, TruckTrailerPairing
from apps.documents.matching import normalize_plate
from .serializers import (
    OWNER_FIELDS, VehicleMakeSerializer, VehicleConfigSerializer, VehicleSubTypeSerializer,
    VehicleSerializer, TruckTrailerPairingSerializer,
)

# For the firtst three (Make, Config, Subtype) vehiclemake.object taken from models and vehicle serializer taken from serializer to do the conversions.


class VehicleMakeViewSet(viewsets.ModelViewSet):
    queryset = VehicleMake.objects.all()
    serializer_class = VehicleMakeSerializer
# Below is used to filter the type (truck or trailer) from dropdowns in particular

    def get_queryset(self):
        queryset = super().get_queryset()
        vehicle_type = self.request.query_params.get('vehicle_type')
        if vehicle_type:
            queryset = queryset.filter(vehicle_type=vehicle_type)
        return queryset


class VehicleConfigViewSet(viewsets.ModelViewSet):
    queryset = VehicleConfig.objects.all()
    serializer_class = VehicleConfigSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        vehicle_type = self.request.query_params.get('vehicle_type')
        if vehicle_type:
            queryset = queryset.filter(vehicle_type=vehicle_type)
        return queryset


class VehicleSubTypeViewSet(viewsets.ModelViewSet):
    queryset = VehicleSubType.objects.all()
    serializer_class = VehicleSubTypeSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        vehicle_type = self.request.query_params.get('vehicle_type')
        if vehicle_type:
            queryset = queryset.filter(vehicle_type=vehicle_type)
        return queryset


class VehicleViewSet(DepartmentScopedMixin, viewsets.ModelViewSet):
    # Select releated simplifies the SQL query to join all in one go
    queryset = Vehicle.objects.select_related(
        'make', 'config', 'sub_type', 'department').all()
    serializer_class = VehicleSerializer

    def get_queryset(self):
        queryset = self.scope_by_department(super().get_queryset())
        vehicle_type = self.request.query_params.get('type')
        if vehicle_type:
            queryset = queryset.filter(type=vehicle_type)
        return queryset


# Below Decorator and function for CSV Bulk uploads


    @action(detail=False, methods=['post'])
    def bulk(self, request):
        rows = request.data
        if not isinstance(rows, list):
            return Response({'error': 'Expected a list'}, status=400)
        created = updated = 0
        errors = []
        # Existing vehicles are matched on the plate (154HK = 154 HK = 154/HK)
        everywhere = {}
        for vid, reg in Vehicle.objects.values_list('id', 'reg_no'):
            everywhere.setdefault(normalize_plate(reg), []).append(vid)
        mine = set(self.scope_by_department(Vehicle.objects.all()).values_list('id', flat=True))
        for i, row in enumerate(rows):
            row = dict(row)
            for field in OWNER_FIELDS:
                row[field] = str(row.get(field) or '').strip()
            matches = everywhere.get(normalize_plate(row.get('reg_no')), []) if row.get('reg_no') else []
            if matches:
                # Already on file: only the owner details are filled in or changed
                reg = str(row.get('reg_no')).strip()
                if len(matches) > 1 or matches[0] not in mine:
                    errors.append({'row': i + 1, 'message': f'Reg No "{reg}" already exists'})
                    continue
                values = {f: row[f] for f in OWNER_FIELDS if row[f]}
                if not values:
                    errors.append({'row': i + 1, 'message': f'Reg No "{reg}" already exists — '
                                   'only Owner/Driver and Phone Number can be updated by upload'})
                    continue
                ser = VehicleSerializer(Vehicle.objects.get(id=matches[0]), data=values,
                                        partial=True, context={'request': request})
                if ser.is_valid():
                    ser.save()
                    updated += 1
                else:
                    errors.append({'row': i + 1, 'message': error_text(ser.errors)})
                continue
            # Accept both 'vehicle_type' (CSV template name) and 'type' (model field name)
            raw = row.pop('vehicle_type', row.pop('type', '')).lower()
            v_type = 'truck' if raw in ('truck', 'trucks') else 'trailer' if raw in (
                'trailer', 'trailers') else raw
            row['type'] = v_type
            make_name = row.get('make', '')
            if make_name:
                try:
                    make = VehicleMake.objects.get(
                        name__iexact=make_name, vehicle_type=v_type)
                    row['make'] = make.id
                except VehicleMake.DoesNotExist:
                    errors.append(
                        {'row': i + 1, 'message': f'Make "{make_name}" not found for {v_type}'})
                    continue
            config_name = row.get('config', '')
            if config_name:
                try:
                    config = VehicleConfig.objects.get(
                        name__iexact=config_name, vehicle_type=v_type)
                    row['config'] = config.id
                except VehicleConfig.DoesNotExist:
                    errors.append(
                        {'row': i + 1, 'message': f'Config "{config_name}" not found for {v_type}'})
                    continue
            sub_name = row.get('sub_type', '')
            if sub_name:
                try:
                    sub = VehicleSubType.objects.get(
                        name__iexact=sub_name, vehicle_type=v_type)
                    row['sub_type'] = sub.id
                except VehicleSubType.DoesNotExist:
                    errors.append(
                        {'row': i + 1, 'message': f'Sub Type "{sub_name}" not found for {v_type}'})
                    continue
            else:
                row.pop('sub_type', None)
            if not resolve_department_name(row, i, errors):
                continue
            if 'opal_certified' in row:
                row['opal_certified'] = str(
                    row['opal_certified']).lower() in ('true', '1', 'yes')
            ser = VehicleSerializer(data=row, context={'request': request})
            if ser.is_valid():
                vehicle = ser.save()
                everywhere.setdefault(normalize_plate(vehicle.reg_no), []).append(vehicle.id)
                mine.add(vehicle.id)
                created += 1
            else:
                errors.append({'row': i + 1, 'message': error_text(ser.errors)})
        return Response({'created': created, 'updated': updated, 'errors': errors})


def error_text(errors):
    """{'owner_name': ['...']} → 'owner_name: ...'"""
    return '; '.join(f"{field}: {' '.join(str(m) for m in msgs) if isinstance(msgs, list) else msgs}"
                     for field, msgs in errors.items())


# Use of select_related for joining truck trialer pairs
class TruckTrailerPairingViewSet(viewsets.ModelViewSet):
    queryset = TruckTrailerPairing.objects.select_related(
        'truck', 'trailer').all()
    serializer_class = TruckTrailerPairingSerializer
    permission_classes = OPERATIONS_PERMISSIONS

    def get_queryset(self):
        queryset = Scope(self.request.user).pairings(super().get_queryset())
        if self.request.query_params.get('active_only'):
            # if unpaired is null pairing is active
            queryset = queryset.filter(unpaired_date__isnull=True)
        return queryset
