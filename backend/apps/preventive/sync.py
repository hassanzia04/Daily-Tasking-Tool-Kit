"""Daily km refresh from the IVMS providers.

1. Link each IVMS vehicle to a truck by registration, compared as letters+digits
   (4451MS = 4451 MS = 4451-MS = 4451/MS). If the registration field doesn't
   match, plates written in the description ("OTO - 8042 DS - Volvo") are tried.
   A truck listed by two providers (moved from MiX to CueTrans or back) goes
   to the one that reported most recently.
2. Store each linked unit's latest odometer as the reading for its last trip day.
3. Backfill: when a truck's latest dashboard km (service or manual reading) is
   from a day we hold no IVMS reading for, fetch that week's trip history once.

Runs from the worker once a day at the hour set in the plan settings, or within a
minute of "Refresh now".
"""
import logging
import re
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.documents.matching import normalize_plate
from apps.fleet.models import Vehicle

from .models import (
    OdometerReading, PreventiveSettings, ServiceRecord, TelematicsBackfill,
    TelematicsReading, TelematicsUnit,
)
from .telematics import configured_providers

log = logging.getLogger(__name__)

RETRY_AFTER = timedelta(minutes=15)
BACKFILL_DAYS = 7            # trip history fetched per backfill window
MAX_BACKFILL_WINDOWS = 15    # per refresh, so one run never hammers the API
MAX_BACKFILL_AGE = 400       # days — older anchors are not worth fetching

# "8042 DS", "8042-DS", "8042/DS", "8042DS" inside free text
PLATE_IN_TEXT = re.compile(r'\b(\d{1,5})\s*[-/]?\s*([A-Za-z]{1,3})\b')


def plate_keys(ivms_vehicle):
    keys = [normalize_plate(ivms_vehicle.registration)]
    for digits, letters in PLATE_IN_TEXT.findall(ivms_vehicle.description or ''):
        keys.append(normalize_plate(digits + letters))
    seen, out = set(), []
    for k in keys:
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out


SWITCH_AFTER = timedelta(days=1)


def _rank(ivms_vehicle):
    """Prefer the active unit with the most recent report when two match one truck."""
    last = ivms_vehicle.last_trip_at.timestamp() if ivms_vehicle.last_trip_at else 0
    return (ivms_vehicle.active, last)


def _replaces(new, current):
    """Whether `new` should take the truck from the unit it is linked to now.

    A truck moved between systems (or units) stops reporting on the old one, so
    the newer report wins — but only when clearly newer, so a truck seen live on
    two systems at once never flips back and forth."""
    if new.active != current.active:
        return new.active
    if new.last_trip_at is None:
        return False
    if current.last_trip_at is None:
        return True
    return new.last_trip_at - current.last_trip_at > SWITCH_AFTER


def _trucks_by_plate():
    # Two trucks written differently ("6589 DS" / "6589DS") are one plate to the
    # IVMS — link the one whose department runs the plan
    same_plate = {}
    for v in Vehicle.objects.filter(type='truck', retired_on__isnull=True).select_related('department'):
        same_plate.setdefault(normalize_plate(v.reg_no), []).append(v)
    return {
        key: max(found, key=lambda v: (v.department.preventive_maintenance, v.department.is_active, v.id))
        for key, found in same_plate.items()
    }


def link_all(fetched):
    """Match the IVMS vehicles of every provider to trucks, one unit per truck.

    fetched: [(provider, [IvmsVehicle])]. When several units match one truck — a
    truck moved from MiX to CueTrans (or back) still listed by both, or a unit
    swap within one system — the most recent report wins (see _replaces).
    Returns ({provider code: {truck id: IvmsVehicle}}, unmatched list)."""
    trucks = _trucks_by_plate()
    current = {u.vehicle_id: (u.provider, u.external_id) for u in TelematicsUnit.objects.all()}
    candidates = {}
    unmatched = []
    for provider, ivms_vehicles in fetched:
        for iv in ivms_vehicles:
            truck = next((trucks[k] for k in plate_keys(iv) if k in trucks), None)
            if truck is None:
                if iv.active:
                    unmatched.append({'provider': provider.name, 'id': iv.external_id,
                                      'name': iv.registration or iv.description})
                continue
            candidates.setdefault(truck.id, (truck, []))[1].append((provider, iv))

    linked = {}
    with transaction.atomic():
        for truck, found in candidates.values():
            provider, iv = max(found, key=lambda c: _rank(c[1]))
            now = next((c for c in found if (c[0].code, c[1].external_id) == current.get(truck.id)), None)
            if now is not None and not _replaces(iv, now[1]):
                provider, iv = now
            # The unit may have moved here from another truck
            TelematicsUnit.objects.filter(provider=provider.code, external_id=iv.external_id)                 .exclude(vehicle=truck).delete()
            TelematicsUnit.objects.update_or_create(vehicle=truck, defaults={
                'provider': provider.code, 'external_id': iv.external_id,
                'external_name': (iv.description or iv.registration)[:200],
                'last_odometer_km': Decimal(str(round(iv.odometer_km, 1))) if iv.odometer_km else None,
                'last_trip_at': iv.last_trip_at,
            })
            linked.setdefault(provider.code, {})[truck.id] = iv
    return linked, unmatched


def link_units(provider, ivms_vehicles):
    """One provider's vehicles → (linked {truck id: IvmsVehicle}, unmatched list)."""
    linked, unmatched = link_all([(provider, ivms_vehicles)])
    return linked.get(provider.code, {}), unmatched


def store_latest(provider, linked):
    stored = 0
    for truck_id, iv in linked.items():
        if not iv.odometer_km or not iv.last_trip_at:
            continue
        day = timezone.localtime(iv.last_trip_at).date()
        TelematicsReading.objects.update_or_create(
            vehicle_id=truck_id, provider=provider.code, unit_id=iv.external_id, reading_date=day,
            defaults={'odometer_km': Decimal(str(round(iv.odometer_km, 1)))})
        stored += 1
    return stored


def _anchor_dates(provider_code):
    """{truck id: date of its latest dashboard km} for trucks on this provider."""
    from .plan import pm_trucks
    trucks = pm_trucks().filter(telematics_unit__provider=provider_code) \
        .exclude(pm_settings__use_telematics=False)
    ids = list(trucks.values_list('id', flat=True))
    dates = {}
    for vid, day in ServiceRecord.objects.filter(vehicle_id__in=ids).values_list('vehicle_id', 'service_date'):
        dates[vid] = max(dates.get(vid, day), day)
    for vid, day in OdometerReading.objects.filter(vehicle_id__in=ids).values_list('vehicle_id', 'reading_date'):
        dates[vid] = max(dates.get(vid, day), day)
    return dates


def backfill_dates(provider_code, today):
    """Anchor days with no IVMS reading on that day or the day before, not yet fetched."""
    units = {u.vehicle_id: u.external_id for u in TelematicsUnit.objects.filter(provider=provider_code)}
    windows = list(TelematicsBackfill.objects.filter(provider=provider_code).values_list('from_date', 'up_to'))
    needed = set()
    for vid, day in _anchor_dates(provider_code).items():
        if day >= today or (today - day).days > MAX_BACKFILL_AGE or vid not in units:
            continue
        if any(start <= day <= end for start, end in windows):
            continue
        has = TelematicsReading.objects.filter(
            vehicle_id=vid, provider=provider_code, unit_id=units[vid],
            reading_date__range=(day - timedelta(days=1), day)).exists()
        if not has:
            needed.add(day)
    return sorted(needed, reverse=True)


def backfill(provider, today):
    units = {u.external_id: u.vehicle_id for u in TelematicsUnit.objects.filter(provider=provider.code)}
    windows = stored = 0
    covered = []
    for day in backfill_dates(provider.code, today):
        if windows >= MAX_BACKFILL_WINDOWS:
            break
        if any(start <= day <= end for start, end in covered):
            continue
        start = day - timedelta(days=BACKFILL_DAYS - 1)
        odometers = provider.fetch_daily_odometers(start, day)
        windows += 1
        with transaction.atomic():
            for external_id, days in odometers.items():
                vid = units.get(external_id)
                if vid is None:
                    continue
                for reading_date, km in days.items():
                    TelematicsReading.objects.update_or_create(
                        vehicle_id=vid, provider=provider.code, unit_id=external_id,
                        reading_date=reading_date,
                        defaults={'odometer_km': Decimal(str(round(km, 1)))})
                    stored += 1
            TelematicsBackfill.objects.update_or_create(
                provider=provider.code, up_to=day, defaults={'from_date': start})
        covered.append((start, day))
    return windows, stored


def sync_all(today=None):
    """Refresh every configured provider. Returns (summary, unmatched)."""
    today = today or timezone.localdate()
    providers = configured_providers()
    if not providers:
        return 'skipped — no IVMS provider configured (set MIX_* or CUETRANS_* in .env)', []
    # Fetch every provider first: a truck may be listed by more than one
    fetched = [(provider, provider.fetch_vehicles()) for provider in providers]
    linked_by, unmatched = link_all(fetched)
    parts = []
    for provider in providers:
        linked = linked_by.get(provider.code, {})
        stored = store_latest(provider, linked)
        windows = history = 0
        if getattr(provider, 'has_history', True):
            windows, history = backfill(provider, today)
        part = f'{provider.name}: {len(linked)} trucks linked, {stored} odometers updated'
        if windows:
            part += f', {history} past readings from {windows} history fetch(es)'
        parts.append(part)
    return '; '.join(parts), unmatched


def _claim(cfg, now, today, requested):
    qs = PreventiveSettings.objects.filter(pk=cfg.pk)
    if requested:
        return qs.filter(sync_requested_at__isnull=False).update(
            sync_requested_at=None, last_sync_attempt_at=now) == 1
    qs = qs.filter(Q(last_sync_on__isnull=True) | ~Q(last_sync_on=today)).filter(
        Q(last_sync_attempt_at__isnull=True) | Q(last_sync_attempt_at__lte=now - RETRY_AFTER))
    return qs.update(last_sync_attempt_at=now) == 1


def run_due_sync(now=None):
    """Called by the worker about once a minute. Returns an outcome string when it ran."""
    now = now or timezone.now()
    local = timezone.localtime(now)
    today = local.date()
    cfg = PreventiveSettings.get()
    requested = cfg.sync_requested_at is not None
    due = cfg.sync_enabled and local.hour >= cfg.sync_hour and cfg.last_sync_on != today
    if not (requested or due) or not _claim(cfg, now, today, requested):
        return None
    try:
        summary, unmatched = sync_all(today)
    except Exception as exc:
        log.exception('IVMS km refresh failed')
        PreventiveSettings.objects.filter(pk=cfg.pk).update(last_sync_error=str(exc)[:2000])
        return f'failed: {exc}'
    PreventiveSettings.objects.filter(pk=cfg.pk).update(
        last_sync_on=today, last_sync_at=now, last_sync_result=summary,
        last_sync_error='', last_sync_unmatched=unmatched)
    return summary
