"""CueTrans IVMS REST API (Bahwan CyberTek).

Two JSON POST calls, both carrying the account's api_key in the query string:
  getIVMSLoginToken  {userName, password} → {loginToken}
  getIVMSLiveStatus  {loginToken}         → {isError, error, data: [vehicle, ...]}

Each vehicle gives vehiclePlateNo ("7963 MR"), odometer (km), and lastUpdate
(epoch milliseconds) — the moment that odometer was reported. CueTrans offers no
trip history, so past days can't be backfilled: readings build up one per day
from the daily refresh onwards.

Credentials come from the environment (CUETRANS_API_KEY, CUETRANS_USERNAME,
CUETRANS_PASSWORD).
"""
from datetime import datetime, timezone as dt_timezone

import requests
from django.conf import settings

from . import IvmsVehicle, ProviderError


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _text(value):
    value = str(value or '').strip()
    return '' if value.upper() == 'NA' else value


def _error_text(error):
    """Errors come as a string, or as {"code": "API_KEY_MISSING", "message": "..."}."""
    if isinstance(error, dict):
        return error.get('message') or error.get('code') or 'error'
    return str(error or 'error')


class CueTransProvider:
    code = 'cuetrans'
    name = 'CueTrans IVMS'
    has_history = False

    def __init__(self, base_url, api_key, username, password, timeout=120):
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key
        self.username, self.password = username, password
        self.timeout = timeout
        self.session = requests.Session()
        self.token = None

    @classmethod
    def from_settings(cls):
        if not (settings.CUETRANS_API_KEY and settings.CUETRANS_USERNAME and settings.CUETRANS_PASSWORD):
            return None
        return cls(settings.CUETRANS_API_URL, settings.CUETRANS_API_KEY,
                   settings.CUETRANS_USERNAME, settings.CUETRANS_PASSWORD)

    def _call(self, method, payload):
        try:
            resp = self.session.post(f'{self.base_url}/{method}', params={'api_key': self.api_key},
                                     json=payload, timeout=self.timeout)
        except requests.RequestException as exc:
            # The message may hold the URL with the api_key — keep it out of logs and the UI
            raise ProviderError(f'CueTrans {method}: {type(exc).__name__}') from None
        try:
            data = resp.json()
        except ValueError:
            raise ProviderError(f'CueTrans {method}: HTTP {resp.status_code}, unreadable reply') from None
        if not isinstance(data, dict):
            raise ProviderError(f'CueTrans {method}: HTTP {resp.status_code}, unexpected reply')
        if data.get('isError') or data.get('error'):
            raise ProviderError(f'CueTrans {method}: {_error_text(data.get("error"))}')
        if resp.status_code >= 400:
            raise ProviderError(f'CueTrans {method}: HTTP {resp.status_code}')
        return data

    def login(self):
        data = self._call('getIVMSLoginToken', {'userName': self.username, 'password': self.password})
        token = data.get('loginToken')
        if not token:
            raise ProviderError('CueTrans login failed (no token) — check CUETRANS_* settings')
        self.token = token

    # ── Provider interface ────────────────────────────────────────────────────
    def fetch_vehicles(self):
        self.login()     # a fresh token per refresh — they aren't documented to last
        data = self._call('getIVMSLiveStatus', {'loginToken': self.token})
        out = []
        for row in data.get('data') or []:
            if not isinstance(row, dict):
                continue
            vid = _text(row.get('vehicleId'))
            if not vid:
                continue
            odometer = _float(row.get('odometer'))
            millis = _float(row.get('lastUpdate'))
            updated = datetime.fromtimestamp(millis / 1000, tz=dt_timezone.utc) if millis else None
            out.append(IvmsVehicle(
                external_id=vid,
                registration=_text(row.get('vehiclePlateNo')),
                description=_text(row.get('vehicleType')),
                active=True,
                odometer_km=odometer if odometer and odometer > 0 else None,
                last_trip_at=updated,
            ))
        return out

    def fetch_daily_odometers(self, start_date, end_date):
        return {}    # no history API
