"""Which documents a driver/vehicle needs and whether they are in date."""
import calendar
from datetime import date as date_type, timedelta

from .models import Document, DocumentType


def asset_kind(asset):
    return 'driver' if hasattr(asset, 'civil_id') else asset.type


def requires_opal(asset):
    return bool(asset.opal_certified or (asset.department and asset.department.opal_only))


def applicable_types(asset, types=None):
    kind = asset_kind(asset)
    opal = requires_opal(asset)
    types = types if types is not None else DocumentType.objects.filter(is_active=True)
    return [t for t in types if t.applies_to == kind and (opal or not t.opal_only)]


def add_months(day, months):
    month_index = day.month - 1 + months
    year, month = day.year + month_index // 12, month_index % 12 + 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


def calculated_expiry(document_type, issue_date):
    """Issue date + validity period, up to the day before the anniversary."""
    if document_type.expiry_rule != 'none' and issue_date and document_type.validity_months:
        return add_months(issue_date, document_type.validity_months) - timedelta(days=1)
    return None


def endorsement_expiry(document_type, endorsements):
    """Latest expiry among the accepted endorsements, or None when none are accepted.
    endorsements: [{'name', 'expiry_date'}] with dates already parsed."""
    dates = [e['expiry_date'] for e in endorsements
             if e.get('expiry_date') and document_type.accepts(e.get('name', ''))]
    return max(dates) if dates else None


def has_accepted_endorsement(document):
    t = document.document_type
    if not t.accepted_list():
        return True
    return any(t.accepts(e.name) for e in document.endorsements.all())


def document_status(document, on_date=None):
    """valid | expiring | expired | invalid (endorsement missing) | no_expiry"""
    on_date = on_date or date_type.today()
    if not has_accepted_endorsement(document):
        return 'invalid'
    if document.document_type.expiry_rule == 'none' and not document.expiry_date:
        return 'no_expiry'
    if not document.expiry_date or document.expiry_date < on_date:
        return 'expired'
    if document.expiry_date <= on_date + timedelta(days=document.document_type.warning_days):
        return 'expiring'
    return 'valid'


def current_documents(asset):
    field = 'driver' if asset_kind(asset) == 'driver' else 'vehicle'
    docs = Document.objects.filter(**{field: asset}, is_current=True) \
        .select_related('document_type').prefetch_related('endorsements')
    return {d.document_type_id: d for d in docs}


def asset_compliance(asset, on_date=None, types=None):
    """[{type, document, status}] for every type the asset needs — status 'missing' when absent."""
    current = current_documents(asset)
    rows = []
    for t in applicable_types(asset, types):
        doc = current.get(t.id)
        rows.append({
            'type': t,
            'document': doc,
            'status': document_status(doc, on_date) if doc else 'missing',
        })
    return rows


# ── Fleet-wide view (dashboard + expiry digest) ───────────────────────────────

STATUS_RANK = {'expired': 0, 'missing': 0, 'invalid': 0, 'expiring': 1,
               'valid': 2, 'no_expiry': 2, 'not_held': 3, 'na': 4}


def compliance_matrix(drivers, vehicles, on_date=None, types=None):
    """Every driver/vehicle × every active type, in three queries.

    Cell status: valid | expiring | expired | invalid | no_expiry
                 | missing (required, none on file) | not_held (optional, none on file)
                 | na (type doesn't apply, e.g. OPAL-only for a non-OPAL truck)
    """
    on_date = on_date or date_type.today()
    types = list(types if types is not None else DocumentType.objects.filter(is_active=True))
    drivers, vehicles = list(drivers), list(vehicles)
    docs = (Document.objects.filter(is_current=True)
            .filter(models_q(drivers, vehicles))
            .select_related('document_type').prefetch_related('endorsements'))
    by_asset = {}
    for d in docs:
        key = ('driver', d.driver_id) if d.driver_id else ('vehicle', d.vehicle_id)
        by_asset.setdefault(key, {})[d.document_type_id] = d

    rows = []
    for asset in vehicles + drivers:
        is_driver = asset_kind(asset) == 'driver'
        held = by_asset.get(('driver' if is_driver else 'vehicle', asset.id), {})
        needed = {t.id for t in applicable_types(asset, types)}
        cells = {}
        for t in types:
            if t.applies_to != asset_kind(asset):
                continue
            doc = held.get(t.id)
            if doc:
                status = document_status(doc, on_date)
            elif t.id not in needed:
                status = 'na'
            else:
                status = 'missing' if t.mandatory else 'not_held'
            cells[t.id] = {'status': status, 'document': doc}
        worst = min((STATUS_RANK[c['status']] for c in cells.values()), default=4)
        rows.append({'asset': asset, 'kind': asset_kind(asset), 'cells': cells, 'worst': worst})
    return types, rows


def models_q(drivers, vehicles):
    from django.db.models import Q
    return Q(driver_id__in=[d.id for d in drivers]) | Q(vehicle_id__in=[v.id for v in vehicles])


def tracked_assets(department_ids=None):
    """Drivers (not inactive) and vehicles, optionally limited to some departments.
    Retired ones are left out — their documents stay on file but are no longer chased."""
    from apps.drivers.models import Driver
    from apps.fleet.models import Vehicle
    drivers = Driver.objects.exclude(status='inactive').filter(retired_on__isnull=True).select_related('department')
    vehicles = Vehicle.objects.filter(retired_on__isnull=True).select_related('department')
    if department_ids is not None:
        drivers = drivers.filter(department_id__in=department_ids)
        vehicles = vehicles.filter(department_id__in=department_ids)
    return drivers.order_by('full_name'), vehicles.order_by('type', 'reg_no')
