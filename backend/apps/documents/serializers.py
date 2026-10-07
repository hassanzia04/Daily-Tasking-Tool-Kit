import json

from rest_framework import serializers

from apps.core.access import in_scope
from apps.drivers.models import Driver
from apps.fleet.models import Vehicle

from .compliance import document_status
from .models import ComplianceOverride, Document, DocumentEndorsement, DocumentType, SourceFile


class DocumentTypeSerializer(serializers.ModelSerializer):
    document_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = DocumentType
        fields = '__all__'

    def validate(self, data):
        rule = data.get('expiry_rule', getattr(self.instance, 'expiry_rule', 'printed'))
        months = data.get('validity_months', getattr(self.instance, 'validity_months', None))
        if rule == 'validity' and not months:
            raise serializers.ValidationError(
                {'validity_months': 'Enter the validity period in months.'})
        return data


class SourceFileSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.CharField(source='uploaded_by.username', read_only=True)
    counts = serializers.SerializerMethodField()

    class Meta:
        model = SourceFile
        exclude = ['file']
        read_only_fields = [f.name for f in SourceFile._meta.fields if f.name != 'suggestions']

    def get_counts(self, obj):
        states = [s.get('state') for s in obj.suggestions]
        return {'total': len(states), 'pending': states.count('pending'),
                'confirmed': states.count('confirmed'), 'skipped': states.count('skipped')}


class EndorsementSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentEndorsement
        fields = ['name', 'expiry_date']


class DocumentSerializer(serializers.ModelSerializer):
    document_type_name = serializers.CharField(source='document_type.name', read_only=True)
    applies_to = serializers.CharField(source='document_type.applies_to', read_only=True)
    asset_label = serializers.CharField(read_only=True)
    department_name = serializers.SerializerMethodField()
    endorsements = EndorsementSerializer(many=True, read_only=True)
    status = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    source_name = serializers.CharField(source='source.original_name', read_only=True, default=None)

    class Meta:
        model = Document
        exclude = ['file']
        read_only_fields = ['document_type', 'driver', 'vehicle', 'source', 'parts',
                            'is_current', 'superseded_by', 'created_by', 'expiry_source']

    def get_status(self, obj):
        return document_status(obj)

    def get_department_name(self, obj):
        return obj.asset.department.name

    def update(self, instance, validated_data):
        if 'expiry_date' in validated_data and validated_data['expiry_date'] != instance.expiry_date:
            instance.expiry_source = 'manual'
        return super().update(instance, validated_data)


def _json_list(value):
    if isinstance(value, str):
        try:
            value = json.loads(value or '[]')
        except json.JSONDecodeError:
            raise serializers.ValidationError('Invalid JSON.')
    if not isinstance(value, list):
        raise serializers.ValidationError('Expected a list.')
    return value


class EndorsementInput(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    expiry_date = serializers.DateField(required=False, allow_null=True)


class PartInput(serializers.Serializer):
    page = serializers.IntegerField(min_value=1)
    box = serializers.ListField(child=serializers.IntegerField(min_value=0, max_value=1000),
                                required=False, default=list)
    rotation = serializers.ChoiceField(choices=[0, 90, 180, 270], required=False, default=0)

    def validate_box(self, box):
        if box and (len(box) != 4 or box[2] <= box[0] or box[3] <= box[1]):
            raise serializers.ValidationError('Box must be [x0, y0, x1, y1] with x1 > x0 and y1 > y0.')
        return box


class DocumentInput(serializers.Serializer):
    """Shared by review-confirm and manual entry. The user's values win over
    anything the AI read; blank expiry is filled from the type's rule."""
    document_type = serializers.PrimaryKeyRelatedField(queryset=DocumentType.objects.all())
    driver = serializers.PrimaryKeyRelatedField(queryset=Driver.objects.all(), required=False, allow_null=True)
    vehicle = serializers.PrimaryKeyRelatedField(queryset=Vehicle.objects.all(), required=False, allow_null=True)
    number = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')
    issue_date = serializers.DateField(required=False, allow_null=True)
    expiry_date = serializers.DateField(required=False, allow_null=True)
    endorsements = serializers.JSONField(required=False, default=list)
    notes = serializers.CharField(required=False, allow_blank=True, default='')
    # Manual upload of a two-sided card as a single page/photo with both sides on it
    all_sides = serializers.BooleanField(required=False, default=False)

    def validate_endorsements(self, value):
        ser = EndorsementInput(data=_json_list(value), many=True)
        ser.is_valid(raise_exception=True)
        return ser.validated_data

    def validate(self, data):
        doc_type = data['document_type']
        driver, vehicle = data.get('driver'), data.get('vehicle')
        if bool(driver) == bool(vehicle):
            raise serializers.ValidationError({'asset': 'Choose the driver or vehicle this document belongs to.'})
        asset = driver or vehicle
        kind = 'driver' if driver else vehicle.type
        if doc_type.applies_to != kind:
            raise serializers.ValidationError({
                'document_type': f'{doc_type.name} is a {doc_type.get_applies_to_display().lower()} '
                                 f'document, but {driver.full_name if driver else vehicle.reg_no} is a {kind}.'})
        request = self.context.get('request')
        if request and not in_scope(request.user, asset.department):
            raise serializers.ValidationError({'asset': 'You do not have access to this driver/vehicle.'})
        if doc_type.expiry_rule == 'printed' and not data.get('expiry_date') and not (
                doc_type.accepted_list() and data.get('endorsements')) and not (
                doc_type.validity_months and data.get('issue_date')):
            raise serializers.ValidationError({'expiry_date': f'{doc_type.name} needs an expiry date.'})
        if doc_type.expiry_rule == 'validity' and not data.get('expiry_date') and not data.get('issue_date'):
            raise serializers.ValidationError({'issue_date': 'Enter the issue date (expiry is calculated from it).'})
        data['asset'] = asset
        return data


class ConfirmInput(DocumentInput):
    suggestion_id = serializers.CharField(required=False, allow_blank=True)
    parts = serializers.JSONField()

    def validate_parts(self, value):
        ser = PartInput(data=_json_list(value), many=True)
        ser.is_valid(raise_exception=True)
        if not ser.validated_data:
            raise serializers.ValidationError('Pick at least one page.')
        return ser.validated_data

    def validate(self, data):
        data = super().validate(data)
        doc_type = data['document_type']
        if not doc_type.sides_complete(data['parts']):
            raise serializers.ValidationError({'parts': (
                f'{doc_type.name} has {doc_type.sides} sides — add the back side '
                f'(crop it from its page) before filing.')})
        return data


class ComplianceOverrideSerializer(serializers.ModelSerializer):
    driver_name = serializers.CharField(source='driver.full_name', read_only=True)
    truck_reg = serializers.CharField(source='truck.reg_no', read_only=True)
    trailer_reg = serializers.CharField(source='trailer.reg_no', read_only=True, default=None)
    project_name = serializers.CharField(source='project.name', read_only=True, default=None)
    requested_by_name = serializers.CharField(source='requested_by.username', read_only=True)
    decided_by_name = serializers.CharField(source='decided_by.username', read_only=True, default=None)
    trip_no = serializers.SerializerMethodField()

    class Meta:
        model = ComplianceOverride
        fields = '__all__'
        read_only_fields = ['issues', 'status', 'requested_by', 'requested_at',
                            'decided_by', 'decided_at', 'decision_note']

    def get_trip_no(self, obj):
        trip = getattr(obj, 'trip', None)
        return trip.trip_no if trip else None

    def validate_reason(self, value):
        if len(value.strip()) < 5:
            raise serializers.ValidationError('Explain why this trip has to run.')
        return value.strip()
