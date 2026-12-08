"""Bilingual (English + code-mixed Telugu) citizen grievance classifier & smart router."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

from ai.deduplication import haversine_distance_meters

# Department -> (sub_category, keyword_phrases, base_urgency)
_ROUTING_RULES: list[tuple[str, str, tuple[str, ...], float]] = [
    (
        "Pollution Control Department",
        "Pollution – కాలుష్య సమస్యలు",
        (
            "pollution",
            "smoke",
            "dust",
            "air",
            "fumes",
            "smog",
            "chemical",
            "కాలుష్యం",
            "పొగ",
            "దుమ్ము",
        ),
        0.74,
    ),
    (
        "Sanitation Department",
        "Garbage – చెత్త సమస్యలు",
        (
            "garbage",
            "garabage",
            "trash",
            "waste",
            "rubbish",
            "dump",
            "dumping",
            "dustbin",
            "chettha",
            "chetha",
            "kuppa",
            "muriki",
            "smell",
            "stink",
            "kampu",
            "clean",
            "sweeping",
            "చెత్త",
            "మురికి",
        ),
        0.72,
    ),
    (
        "Electricity Department",
        "Street Lights – వీధి దీపాల సమస్యలు",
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
            "వీధి దీప",
            "లైట్",
            "కరెంట్",
        ),
        0.76,
    ),
    (
        "Water & Drainage Department",
        "Water & Drainage – నీరు / డ్రైనేజీ సమస్యలు",
        (
            "water",
            "leak",
            "leakage",
            "lekage",
            "pipe",
            "tap",
            "drainage",
            "drain",
            "sewage",
            "manhole",
            "waterlog",
            "overflow",
            "neellu",
            "neeru",
            "mori",
            "నీరు",
            "డ్రైనేజీ",
        ),
        0.78,
    ),
    (
        "Roads Department",
        "Road Problems – రోడ్ల సమస్యలు",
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
            "pagilindi",
            "kharab",
            "rough",
            "drainage",
            "waterlog",
            "రోడ్డు",
            "గుంత",
            "డ్రైనేజీ",
        ),
        0.70,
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
    text_lower = text.strip().lower()
    combined = f"{hint_condition} {text}".strip().lower()

    best_dept = "Roads Department"
    best_sub = "Road Problems – రోడ్ల సమస్యలు"
    best_base = 0.62
    best_hits: list[str] = []

    for dept, sub_cat, keywords, base_urgency in _ROUTING_RULES:
        text_hits = [kw for kw in keywords if kw in text_lower]
        hits = text_hits if text_hits else [kw for kw in keywords if kw in combined]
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
        f"మీ ఫిర్యాదు {best_dept} ({best_sub}) కు పంపబడింది. "
        f"ప్రాధాన్యత: {priority} | పరిష్కార గడువు: {sla_hours} గంటలు."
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
