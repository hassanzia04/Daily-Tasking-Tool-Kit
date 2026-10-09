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


class ProviderError(Exception):
    pass


def configured_providers():
    """Providers whose credentials are set in the environment."""
    from .mix import MixProvider
    return [p for p in [MixProvider.from_settings()] if p is not None]
