"""Bilingual (English + code-mixed Telugu) citizen grievance classifier & smart router."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

from ai.deduplication import haversine_distance_meters

# Department -> (sub_category, keyword_phrases, base_urgency)
_ROUTING_RULES: list[tuple[str, str, tuple[str, ...], float]] = [
    (
        "Sanitation & Pollution",
        "Garbage / Pollution",
        (
            "garbage",
            "garabage",
            "pollution",
            "smoke",
            "dust",
            "air",
            "trash",
            "waste",
            "rubbish",
            "dump",
            "dumping",
            "dustbin",
            "chettha",
            "chetha",
            "kupp",
            "kuppa",
            "muriki",
            "smell",
            "stink",
            "kamp",
            "kampu",
            "clean",
            "sweeping",
        ),
        0.72,
    ),
    (
        "Drainage & Water Supply",
        "Drainage / Waterlogging",
        (
            "drainage",
            "drain",
            "sewage",
            "manhole",
            "waterlog",
            "waterlogging",
            "flood",
            "overflow",
            "gutter",
            "morii",
            "mori",
            "neellu",
            "neeru",
            "pipe leak",
            "water leak",
            "muddy",
        ),
        0.80,
    ),
    (
        "Street Lighting & Electrical",
        "Street Light / Electrical Hazard",
        (
            "street light",
            "streetlight",
            "light",
            "lights",
            "dark",
            "lamp",
            "pole",
            "electric",
            "wire",
            "shock",
            "current",
            "cheekati",
            "velugu",
            "bulb",
        ),
        0.76,
    ),
    (
        "Traffic & Public Safety",
        "Traffic / Road Hazard",
        (
            "traffic",
            "signal",
            "signage",
            "sign board",
            "accident",
            "unsafe",
            "encroachment",
            "block",
            "blocked",
            "divider",
            "speed breaker",
        ),
        0.78,
    ),
    (
        "Roads & Buildings (R&B)",
        "Potholes & Damaged Road",
        (
            "pothole",
            "potholes",
            "road",
            "crack",
            "cracked",
            "broken",
            "asphalt",
            "tar",
            "patch",
            "damage",
            "damaged",
            "baledu",
            "baaledu",
            "bagaledu",
            "guntalu",
            "gunta",
            "gaddalu",
            "pagilindi",
            "kharab",
            "rough",
        ),
        0.68,
    ),
]

_URGENCY_BOOSTERS: tuple[tuple[str, float], ...] = (
    ("electric wire", 0.25),
    ("shock", 0.25),
    ("accident", 0.22),
    ("hospital", 0.20),
    ("school", 0.18),
    ("ambulance", 0.22),
    ("manhole", 0.20),
    ("sewage", 0.16),
    ("deep", 0.14),
    ("night", 0.12),
    ("urgent", 0.15),
    ("emergency", 0.22),
    ("pramadam", 0.22),
    ("chala", 0.08),
    ("heavy", 0.10),
    ("overflow", 0.12),
)


@dataclass(frozen=True)
class GrievanceClassification:
    department: str
    sub_category: str
    urgency_score: float
    priority: str
    sla_hours: int
    sla_deadline: str
    matched_phrases: list[str]
    ack_en: str
    ack_te: str


def classify_grievance(
    text: str,
    hint_condition: str = "",
    severity_hint: str = "Medium",
    now: Optional[datetime] = None,
) -> GrievanceClassification:
    """Classify short/code-mixed Telugu-English citizen complaints into department, urgency & SLA."""
    combined = f"{hint_condition} {text}".strip().lower()

    best_dept = "Roads & Buildings (R&B)"
    best_sub = "Road Not Good / General"
    best_base = 0.62
    best_hits: list[str] = []

    for dept, sub_cat, keywords, base_urgency in _ROUTING_RULES:
        hits = [kw for kw in keywords if kw in combined]
        if len(hits) > len(best_hits):
            best_dept = dept
            best_sub = sub_cat
            best_base = base_urgency
            best_hits = hits

    sev_bonus = {"high": 0.14, "medium": 0.05, "low": -0.08}.get(
        severity_hint.strip().lower(), 0.0
    )
    boost = 0.0
    for phrase, weight in _URGENCY_BOOSTERS:
        if phrase in combined:
            boost += weight
            if phrase not in best_hits:
                best_hits.append(phrase)

    urgency = max(0.15, min(1.0, round(best_base + sev_bonus + min(0.28, boost), 4)))

    if urgency >= 0.88:
        priority = "Critical"
        sla_hours = 4
    elif urgency >= 0.72:
        priority = "High"
        sla_hours = 24
    elif urgency >= 0.48:
        priority = "Medium"
        sla_hours = 72
    else:
        priority = "Low"
        sla_hours = 168

    current = now or datetime.now(timezone.utc)
    deadline_iso = (current + timedelta(hours=sla_hours)).isoformat()

    ack_en = (
        f"Complaint routed to {best_dept} ({best_sub}). "
        f"Priority: {priority} | SLA: {sla_hours}h."
    )
    ack_te = (
        f"Mee phiryadu {best_dept} ({best_sub}) ki pampabadindi. "
        f"Priority: {priority} | SLA: {sla_hours} gantallo parishkaram."
    )

    return GrievanceClassification(
        department=best_dept,
        sub_category=best_sub,
        urgency_score=urgency,
        priority=priority,
        sla_hours=sla_hours,
        sla_deadline=deadline_iso,
        matched_phrases=best_hits[:6],
        ack_en=ack_en,
        ack_te=ack_te,
    )


def find_duplicate_feedback(
    existing_items: Iterable[dict[str, Any]],
    latitude: float,
    longitude: float,
    department: str,
    place_name: str,
    radius_meters: float = 50.0,
) -> Optional[dict[str, Any]]:
    """Detect duplicate citizen grievances for the same department/issue within 50m or same place."""
    norm_place = place_name.strip().lower()
    for item in existing_items:
        if str(item.get("department", "")).lower() != department.lower():
            continue
        item_place = str(item.get("place_name", "")).strip().lower()
        if norm_place and item_place and norm_place == item_place:
            return item
        lat = item.get("latitude")
        lon = item.get("longitude")
        if lat is not None and lon is not None:
            if haversine_distance_meters(latitude, longitude, float(lat), float(lon)) <= radius_meters:
                return item
    return None
