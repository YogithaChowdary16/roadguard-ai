"""Damage severity classification for road damage detections."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal

SeverityLevel = Literal["Low", "Medium", "High"]

# Relative structural risk weight by normalized road damage category.
DAMAGE_TYPE_WEIGHTS: dict[str, float] = {
    "pothole": 1.0,
    "d40": 1.0,
    "alligator_crack": 0.85,
    "alligator crack": 0.85,
    "alligator": 0.85,
    "d20": 0.85,
    "block_crack": 0.75,
    "block crack": 0.75,
    "block": 0.75,
    "damaged_surface": 0.75,
    "damaged surface": 0.75,
    "edge_crack": 0.65,
    "edge crack": 0.65,
    "edge": 0.65,
    "transverse_crack": 0.55,
    "transverse crack": 0.55,
    "transverse": 0.55,
    "d10": 0.55,
    "longitudinal_crack": 0.45,
    "longitudinal crack": 0.45,
    "longitudinal": 0.45,
    "d00": 0.45,
    "road crack": 0.50,
    "road_crack": 0.50,
    "crack": 0.50,
}


@dataclass(frozen=True)
class DetectionMetrics:
    """Minimal detection geometry required for severity scoring."""

    damage_type: str
    confidence: float
    area_ratio: float


def compute_box_area_ratio(
    bbox_xyxy: tuple[float, float, float, float],
    image_width: int,
    image_height: int,
) -> float:
    """Return bounding box area divided by total image area, clamped to [0, 1]."""
    if image_width <= 0 or image_height <= 0:
        return 0.0
    x1, y1, x2, y2 = bbox_xyxy
    box_w = max(0.0, x2 - x1)
    box_h = max(0.0, y2 - y1)
    ratio = (box_w * box_h) / float(image_width * image_height)
    return max(0.0, min(1.0, ratio))


def classify_single_detection_severity(
    damage_type: str,
    confidence: float,
    area_ratio: float,
) -> tuple[SeverityLevel, float]:
    """
    Score a single detection from 0.0 to 1.0 and classify as Low, Medium, or High.

    Combines damage type structural risk, normalized bounding-box footprint, and
    model confidence.
    """
    normalized_type = damage_type.strip().lower().replace("-", "_")
    type_weight = DAMAGE_TYPE_WEIGHTS.get(normalized_type, 0.60)

    # A pothole covering >= 8% of the road frame is large in street-level captures.
    scaled_area = min(1.0, area_ratio / 0.08)
    clamped_conf = max(0.0, min(1.0, confidence))

    score = (0.45 * type_weight) + (0.40 * scaled_area) + (0.15 * clamped_conf)

    if score >= 0.72 or (type_weight >= 0.95 and area_ratio >= 0.05):
        return "High", round(score, 4)
    if score >= 0.45 or area_ratio >= 0.02:
        return "Medium", round(score, 4)
    return "Low", round(score, 4)


def classify_overall_severity(
    detections: Iterable[DetectionMetrics],
) -> tuple[SeverityLevel, float]:
    """
    Aggregate frame-level severity across all detections in an image.

    Multiple distinct damages in the same frame increase the overall severity
    score via a bounded density bonus.
    """
    items = list(detections)
    if not items:
        return "Low", 0.0

    best_score = 0.0
    total_area = 0.0
    for item in items:
        _, single_score = classify_single_detection_severity(
            damage_type=item.damage_type,
            confidence=item.confidence,
            area_ratio=item.area_ratio,
        )
        best_score = max(best_score, single_score)
        total_area += item.area_ratio

    density_bonus = min(0.18, max(0, len(items) - 1) * 0.06)
    combined_area_bonus = 0.08 if total_area >= 0.12 else 0.0
    overall_score = min(1.0, best_score + density_bonus + combined_area_bonus)

    if overall_score >= 0.72:
        return "High", round(overall_score, 4)
    if overall_score >= 0.45:
        return "Medium", round(overall_score, 4)
    return "Low", round(overall_score, 4)
