"""Are the driver, truck and trailer cleared to run a trip on a given date?

Only document types marked "blocks trips" count. OPAL documents are required
when the driver/vehicle is OPAL-certified, its department is OPAL-only, or the
trip's project is OPAL-only. Judged as of the TRIP date, across current and
history documents — so a backdated trip is checked against what was valid then.
"""
from django.db.models import Q

from .compliance import asset_kind
from .models import ComplianceOverride, ComplianceSettings, Document, DocumentType


def _needs_opal(asset, project):
    return bool(asset.opal_certified or (asset.department and asset.department.opal_only)
                or (project and project.opal_requirement == 'opal_only'))


def _covers(document, on_date):
    t = document.document_type
    if document.issue_date and document.issue_date > on_date:
        return False
    if t.accepted_list() and not any(t.accepts(e.name) for e in document.endorsements.all()):
        return False
    if t.expiry_rule == 'none' and not document.expiry_date:
        return True
    return bool(document.expiry_date and document.expiry_date >= on_date)


def asset_issues(asset, on_date, project=None, types=None):
    if asset is None:
        return []
    kind = asset_kind(asset)
    opal = _needs_opal(asset, project)
    types = types if types is not None else list(DocumentType.objects.filter(is_active=True, blocks_trips=True))
    field = 'driver' if kind == 'driver' else 'vehicle'
    docs = {}
    for d in (Document.objects.filter(**{field: asset}, document_type__in=[t.id for t in types])
              .select_related('document_type').prefetch_related('endorsements')):
        docs.setdefault(d.document_type_id, []).append(d)

    label = asset.full_name if kind == 'driver' else asset.reg_no
    issues = []
    for t in types:
        if t.applies_to != kind or (t.opal_only and not opal):
            continue
        held = docs.get(t.id, [])
        if any(_covers(d, on_date) for d in held):
            continue
        if not held:
            status, expiry = 'missing', None
        else:
            latest = max(held, key=lambda d: d.expiry_date or on_date.min)
            accepted = not t.accepted_list() or any(t.accepts(e.name) for e in latest.endorsements.all())
            status = 'expired' if accepted else 'invalid'
            expiry = latest.expiry_date
        issues.append({
            'asset_kind': kind, 'asset_id': asset.id, 'asset': label,
            'document_type_id': t.id, 'document_type': t.name,
            'status': status, 'expiry_date': expiry.isoformat() if expiry else None,
        })
    return issues


def trip_issues(on_date, driver, truck, trailer=None, project=None):
    types = list(DocumentType.objects.filter(is_active=True, blocks_trips=True))
    return [i for asset in (driver, truck, trailer) for i in asset_issues(asset, on_date, project, types)]


def describe(issue):
    text = {'missing': 'not on file', 'invalid': 'no accepted category',
            'expired': f'expired {issue["expiry_date"]}' if issue['expiry_date'] else 'expired'}[issue['status']]
    return f'{issue["asset"]}: {issue["document_type"]} {text}'


def find_override(on_date, driver, truck, trailer):
    """An approved, unused override for exactly this combination."""
    return (ComplianceOverride.objects
            .filter(status='approved', date=on_date, driver=driver, truck=truck)
            .filter(Q(trailer=trailer) if trailer else Q(trailer__isnull=True))
            .order_by('decided_at').first())


def mode():
    return ComplianceSettings.get().trip_check
