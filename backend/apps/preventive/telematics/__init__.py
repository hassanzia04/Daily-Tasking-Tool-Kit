"""IVMS providers that report truck odometers.

Each provider gives two things:
  fetch_vehicles()                  → [IvmsVehicle] with the latest odometer
  fetch_daily_odometers(start, end) → {external_id: {local date: odometer km at end of day}}
Add a new provider by writing a class with those methods and listing it in
configured_providers(). Vehicles on no provider simply use manual readings.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class IvmsVehicle:
    external_id: str
    registration: str
    description: str
    active: bool
    odometer_km: Optional[float]
    last_trip_at: Optional[datetime]   # timezone-aware


# Providers whose odometer is taken as the truck's dashboard km: the plan uses it
# as the current km and compares it with the last service. Other providers'
# odometers are only trusted for km driven between two of their own readings.
DASHBOARD_ODOMETER_PROVIDERS = {'cuetrans'}


class ProviderError(Exception):
    pass


def configured_providers():
    """Providers whose credentials are set in the environment. A truck listed by
    two of them goes to the one that reported most recently (sync.link_all)."""
    from .cuetrans import CueTransProvider
    from .mix import MixProvider
    providers = [MixProvider.from_settings(), CueTransProvider.from_settings()]
    return [p for p in providers if p is not None]
