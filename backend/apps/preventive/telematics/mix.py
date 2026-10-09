"""MiX Telematics FMWeb SOAP API.

Latest odometers: GetVehiclesList (one call for the whole fleet) — LastOdometer is
the end odometer of each vehicle's most recent trip, in km.
History: GetTripsWithTotalsForDateRange (whole fleet) — the odometer of each trip,
used to find the odometer at the end of past days.

Credentials come from the environment (MIX_USERNAME, MIX_PASSWORD,
MIX_ORGANISATION_ID); MiX date-times are read in MIX_TIME_ZONE (default UTC).
"""
import logging
import xml.etree.ElementTree as ET
from datetime import datetime, time, timedelta
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

import requests
from django.conf import settings
from django.utils import timezone

from . import IvmsVehicle, ProviderError

log = logging.getLogger(__name__)

NS_CORE = 'http://www.omnibridge.com/SDKWebServices/Core'
NS_ASSET = 'http://www.omnibridge.com/SDKWebServices/AssetData'
NEVER = '1753'   # MiX placeholder year for "never"


def _local(el):
    return el.tag.rsplit('}', 1)[-1]


def _find_all(root, name):
    return [el for el in root.iter() if _local(el) == name]


def _child(el, name):
    for c in el:
        if _local(c) == name:
            return (c.text or '').strip()
    return ''


def _float(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


class MixProvider:
    code = 'mix'
    name = 'MiX Telematics'

    def __init__(self, base_url, username, password, organisation_id, time_zone='UTC', timeout=120):
        self.base_url = base_url.rstrip('/')
        self.username, self.password = username, password
        self.organisation_id = organisation_id
        self.tz = ZoneInfo(time_zone)
        self.timeout = timeout
        self.session = requests.Session()
        self.token = None

    @classmethod
    def from_settings(cls):
        if not (settings.MIX_USERNAME and settings.MIX_PASSWORD and settings.MIX_ORGANISATION_ID):
            return None
        return cls(settings.MIX_API_URL, settings.MIX_USERNAME, settings.MIX_PASSWORD,
                   settings.MIX_ORGANISATION_ID, settings.MIX_TIME_ZONE)

    # ── SOAP ──────────────────────────────────────────────────────────────────
    def _call(self, path, ns, method, body, with_token=True):
        header = (f'<soap:Header><TokenHeader xmlns="{ns}"><Token>{escape(self.token)}</Token>'
                  f'</TokenHeader></soap:Header>') if with_token else ''
        envelope = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<soap:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            'xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
            'xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
            f'{header}<soap:Body><{method} xmlns="{ns}">{body}</{method}></soap:Body>'
            '</soap:Envelope>'
        )
        try:
            resp = self.session.post(
                f'{self.base_url}/{path}', data=envelope.encode('utf-8'), timeout=self.timeout,
                headers={'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': f'{ns}/{method}'})
        except requests.RequestException as exc:
            raise ProviderError(f'MiX {method}: {exc}') from exc
        try:
            root = ET.fromstring(resp.content)
        except ET.ParseError as exc:
            raise ProviderError(f'MiX {method}: HTTP {resp.status_code}, unreadable reply') from exc
        fault = _find_all(root, 'faultstring')
        if fault:
            raise ProviderError(f'MiX {method}: {fault[0].text}')
        if resp.status_code >= 400:
            raise ProviderError(f'MiX {method}: HTTP {resp.status_code}')
        return root

    def login(self):
        body = (f'<UserName>{escape(self.username)}</UserName>'
                f'<Password>{escape(self.password)}</Password><ApplicationID/>')
        root = self._call('CoreWebSvc/CoreWS.asmx', NS_CORE, 'Login', body, with_token=False)
        indicator = next((el.text for el in _find_all(root, 'Indicator')), '')
        token = next((el.text for el in _find_all(root, 'Token') if el.text), '')
        if indicator != 'Success' or not token:
            raise ProviderError(f'MiX login failed ({indicator or "no token"}) — check MIX_* settings')
        self.token = token

    def _ensure_login(self):
        if not self.token:
            self.login()

    def _datetime(self, text):
        """MiX date-time text → aware datetime (None for blanks and the 1753 placeholder)."""
        if not text or text.startswith(NEVER):
            return None
        text = text.strip().replace('Z', '+00:00')
        try:
            value = datetime.fromisoformat(text)
        except ValueError:
            try:
                value = datetime.fromisoformat(text[:19])
            except ValueError:
                return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=self.tz)
        return value

    # ── Provider interface ────────────────────────────────────────────────────
    def fetch_vehicles(self):
        self._ensure_login()
        root = self._call('AssetDataWebSvc/VehicleProcessesWS.asmx', NS_ASSET, 'GetVehiclesList',
                          f'<OrganisationID>{escape(str(self.organisation_id))}</OrganisationID>')
        out = []
        for el in _find_all(root, 'Vehicle'):
            vid = _child(el, 'ID')
            if not vid:
                continue
            odometer = _float(_child(el, 'LastOdometer'))
            out.append(IvmsVehicle(
                external_id=vid,
                registration=_child(el, 'RegistrationNumber'),
                description=_child(el, 'Description'),
                active=_child(el, 'Active').lower() == 'true',
                odometer_km=odometer if odometer and odometer > 0 else None,
                last_trip_at=self._datetime(_child(el, 'LastTrip')),
            ))
        return out

    def fetch_trips(self, start_date, end_date):
        """[(vehicle id, trip start, trip end, distance km, odometer km)] for local dates start..end."""
        self._ensure_login()
        local_tz = timezone.get_current_timezone()
        start = datetime.combine(start_date, time.min, tzinfo=local_tz).astimezone(self.tz)
        end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=local_tz).astimezone(self.tz)
        body = (f'<StartDateTime>{start.replace(tzinfo=None).isoformat(timespec="seconds")}</StartDateTime>'
                f'<EndDateTime>{end.replace(tzinfo=None).isoformat(timespec="seconds")}</EndDateTime>')
        root = self._call('AssetDataWebSvc/TripProcessesWS.asmx', NS_ASSET,
                          'GetTripsWithTotalsForDateRange', body)
        trips = []
        for el in _find_all(root, 'TripWithTotals'):
            trip = next((c for c in el if _local(c) == 'Trip'), None)
            if trip is None:
                continue
            ended = self._datetime(_child(trip, 'TripEnd'))
            odometer = _float(_child(el, 'Odometer'))
            if ended is None or not odometer:
                continue
            trips.append((_child(trip, 'VehicleID'), self._datetime(_child(trip, 'TripStart')) or ended,
                          ended, _float(_child(el, 'TripDistance')) or 0.0, odometer))
        return trips

    def fetch_daily_odometers(self, start_date, end_date):
        trips = self.fetch_trips(start_date, end_date)
        odometer_is_start = trip_odometer_is_start(trips)
        local_tz = timezone.get_current_timezone()
        days = {}
        latest = {}
        for vid, _, ended, distance, odometer in trips:
            day = ended.astimezone(local_tz).date()
            if not (start_date <= day <= end_date):
                continue
            km = odometer + distance if odometer_is_start else odometer
            key = (vid, day)
            if key not in latest or ended > latest[key]:
                latest[key] = ended
                days.setdefault(vid, {})[day] = km
        return days


def trip_odometer_is_start(trips):
    """Whether a trip's Odometer is taken at its start rather than its end.

    Between consecutive trips of one vehicle, the odometer difference equals the
    later trip's distance if odometers are end readings, or the earlier trip's
    distance if they are start readings. Majority vote; end readings by default.
    """
    by_vehicle = {}
    for vid, started, _, distance, odometer in trips:
        by_vehicle.setdefault(vid, []).append((started, distance, odometer))
    votes_end = votes_start = 0
    for rows in by_vehicle.values():
        rows.sort()
        for (_, d1, o1), (_, d2, o2) in zip(rows, rows[1:]):
            diff = o2 - o1
            if abs(d1 - d2) < 0.5:
                continue                      # can't tell these two apart
            tol = max(0.5, 0.02 * max(d1, d2))
            matches_end, matches_start = abs(diff - d2) <= tol, abs(diff - d1) <= tol
            if matches_end and not matches_start:
                votes_end += 1
            elif matches_start and not matches_end:
                votes_start += 1
    if votes_start > votes_end:
        log.info('MiX trip odometers look like start readings (%s vs %s votes)', votes_start, votes_end)
    return votes_start > votes_end
