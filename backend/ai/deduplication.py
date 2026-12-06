"""Spatial and temporal deduplication for automatic road damage reports."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

EARTH_RADIUS_METERS = 6_371_000.0


def haversine_distance_meters(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Compute great-circle distance in meters between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(d_lambda / 2.0) ** 2)
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_METERS * c


def _parse_iso_timestamp(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value.strip():
        normalized = value.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(normalized)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _normalize_damage_label(label: str) -> str:
    return label.strip().lower().replace("_", " ")


def find_duplicate_report(
    existing_reports: Iterable[dict[str, Any]],
    latitude: float,
    longitude: float,
    damage_type: str,
    radius_meters: float = 15.0,
    window_seconds: int = 600,
    now: Optional[datetime] = None,
) -> Optional[dict[str, Any]]:
    """
    Return the closest matching existing report if it represents the same damage.

    A report is considered a duplicate when:
    1. Its status is not 'Repaired' (unresolved road damage at that spot), AND
    2. It is within `radius_meters` of the new GPS location, AND
    3. It has the same normalized primary damage type (or was reported within
       `window_seconds` at the exact same spot).
    """
    current_time = now or datetime.now(timezone.utc)
    target_type = _normalize_damage_label(damage_type)

    closest_match: Optional[dict[str, Any]] = None
    closest_distance = float("inf")

    for report in existing_reports:
        status = str(report.get("status", "Pending")).strip().lower()
        if status == "repaired":
            continue

        rep_lat = report.get("latitude")
        rep_lon = report.get("longitude")
        if rep_lat is None or rep_lon is None:
            continue

        distance = haversine_distance_meters(
            latitude, longitude, float(rep_lat), float(rep_lon)
        )
        if distance > radius_meters:
            continue

        rep_type = _normalize_damage_label(str(report.get("damage_type", "")))
        same_type = rep_type == target_type

        created_at = _parse_iso_timestamp(report.get("created_at"))
        within_window = True
        if created_at is not None and window_seconds > 0:
            elapsed = abs((current_time - created_at).total_seconds())
            within_window = elapsed <= window_seconds

        # Active unresolved damage of the same class within radius is always a duplicate,
        # and any damage within half-radius in the short cooldown window is also deduplicated.
        if same_type or (within_window and distance <= (radius_meters * 0.5)):
            if distance < closest_distance:
                closest_distance = distance
                closest_match = report

    return closest_match
