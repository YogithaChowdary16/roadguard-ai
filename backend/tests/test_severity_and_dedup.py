"""Unit tests for severity classification and GPS report deduplication."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from ai.deduplication import find_duplicate_report, haversine_distance_meters
from ai.severity import (
    DetectionMetrics,
    classify_overall_severity,
    classify_single_detection_severity,
    compute_box_area_ratio,
)


class SeverityAndDedupTests(unittest.TestCase):
    def test_compute_box_area_ratio_bounds(self) -> None:
        self.assertEqual(compute_box_area_ratio((0, 0, 100, 100), 1000, 1000), 0.01)
        self.assertEqual(compute_box_area_ratio((0, 0, 2000, 2000), 100, 100), 1.0)
        self.assertEqual(compute_box_area_ratio((0, 0, 10, 10), 0, 100), 0.0)

    def test_severity_levels_low_medium_high(self) -> None:
        low_sev, _ = classify_single_detection_severity("Longitudinal Crack", 0.55, 0.004)
        med_sev, _ = classify_single_detection_severity("Transverse Crack", 0.78, 0.025)
        high_sev, _ = classify_single_detection_severity("Pothole", 0.92, 0.08)

        self.assertEqual(low_sev, "Low")
        self.assertEqual(med_sev, "Medium")
        self.assertEqual(high_sev, "High")

    def test_overall_severity_density_escalation(self) -> None:
        sev, score = classify_overall_severity(
            [
                DetectionMetrics(
                    damage_type="Alligator Crack", confidence=0.88, area_ratio=0.045
                ),
                DetectionMetrics(damage_type="Pothole", confidence=0.82, area_ratio=0.04),
                DetectionMetrics(
                    damage_type="Transverse Crack", confidence=0.79, area_ratio=0.03
                ),
            ]
        )
        self.assertEqual(sev, "High")
        self.assertGreaterEqual(score, 0.72)

    def test_haversine_and_duplicate_detection(self) -> None:
        base_lat, base_lon = 17.385044, 78.486671
        nearby_lat = base_lat + 0.000045
        self.assertLess(
            haversine_distance_meters(base_lat, base_lon, nearby_lat, base_lon), 10.0
        )

        now = datetime.now(timezone.utc)
        existing = [
            {
                "id": "RPT-EXISTING1",
                "damage_type": "Pothole",
                "latitude": base_lat,
                "longitude": base_lon,
                "status": "Pending",
                "created_at": (now - timedelta(minutes=2)).isoformat(),
            },
            {
                "id": "RPT-REPAIRED1",
                "damage_type": "Pothole",
                "latitude": base_lat,
                "longitude": base_lon,
                "status": "Repaired",
                "created_at": (now - timedelta(minutes=1)).isoformat(),
            },
        ]

        dup = find_duplicate_report(
            existing_reports=existing,
            latitude=nearby_lat,
            longitude=base_lon,
            damage_type="pothole",
            radius_meters=15.0,
            window_seconds=600,
            now=now,
        )
        self.assertIsNotNone(dup)
        self.assertEqual(dup["id"], "RPT-EXISTING1")

        far_dup = find_duplicate_report(
            existing_reports=existing,
            latitude=base_lat + 0.002,
            longitude=base_lon,
            damage_type="Pothole",
            radius_meters=15.0,
            window_seconds=600,
            now=now,
        )
        self.assertIsNone(far_dup)


if __name__ == "__main__":
    unittest.main()
