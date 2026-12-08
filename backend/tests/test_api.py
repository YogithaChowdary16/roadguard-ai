"""Integration tests for FastAPI endpoints, report deduplication, and YOLO pipeline wiring."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

from ai.detector import DetectionBox, InferenceResult, RoadDamageDetector
from app.config import Settings
from app.firebase_service import ReportRepository
from app.main import create_app


class _StubbedDetectorForUnitTest(RoadDamageDetector):
    """Test-only detector double simulating YOLO output for API workflow tests."""

    def __init__(self, weights_path: Path) -> None:
        super().__init__(model_path=weights_path)
        self._loaded_source = "test-yolo11-fixture"

    def load(self) -> bool:
        return True

    def status(self) -> dict:
        return {
            "model_loaded": True,
            "weights_present": True,
            "model_path": str(self.model_path),
            "loaded_source": self._loaded_source,
            "confidence_threshold": self.conf_threshold,
            "iou_threshold": self.iou_threshold,
            "image_size": self.image_size,
            "classes": {0: "pothole", 1: "longitudinal_crack"},
            "error": None,
        }

    def predict_ndarray(
        self,
        frame: np.ndarray,
        conf_threshold: float | None = None,
        draw_annotations: bool = True,
    ) -> InferenceResult:
        h, w = frame.shape[:2]
        det = DetectionBox(
            class_id=0,
            raw_class_name="pothole",
            damage_type="Pothole",
            confidence=0.91,
            bbox_xyxy=[20.0, 20.0, 120.0, 120.0],
            normalized_xyxy=[20.0 / w, 20.0 / h, 120.0 / w, 120.0 / h],
            area_ratio=0.0625,
            severity="High",
            severity_score=0.85,
        )
        ok, buf = cv2.imencode(".jpg", frame)
        return InferenceResult(
            detections=[det],
            overall_severity="High",
            overall_severity_score=0.85,
            primary_damage_type="Pothole",
            image_width=w,
            image_height=h,
            inference_ms=12.5,
            model_name="test-yolo11-fixture",
            annotated_image_bytes=buf.tobytes() if (ok and draw_annotations) else None,
        )


def _sample_jpg_bytes() -> bytes:
    img = np.zeros((400, 400, 3), dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (160, 160), (200, 200, 200), -1)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


class ApiIntegrationTests(unittest.TestCase):
    def test_end_to_end_detection_dedup_and_admin_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            test_settings = Settings(
                yolo_model_path=tmp_path / "missing.pt",
                use_local_store_fallback=True,
                local_data_dir=tmp_path / "data",
                duplicate_radius_meters=15.0,
                duplicate_window_seconds=600,
            )
            repo = ReportRepository(test_settings)
            detector = _StubbedDetectorForUnitTest(tmp_path / "road_damage_yolo11n.pt")
            app = create_app(detector=detector, repository=repo)
            client = TestClient(app)

            health = client.get("/health")
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.json()["status"], "ok")

            prof_res = client.post(
                "/api/v1/users/profile",
                json={
                    "uid": "user-123",
                    "name": "Alex Driver",
                    "email": "alex@example.com",
                    "role": "user",
                },
            )
            self.assertEqual(prof_res.status_code, 200)
            self.assertEqual(prof_res.json()["role"], "user")

            reg_res = client.post(
                "/api/v1/users/register",
                json={
                    "name": "Kiran Officer",
                    "email": "kiran@roads.gov.in",
                    "password": "secret123",
                    "role": "admin",
                    "phone": "9876543210",
                    "department": "R&B Department",
                },
            )
            self.assertEqual(reg_res.status_code, 200)
            self.assertEqual(reg_res.json()["name"], "Kiran Officer")
            self.assertEqual(reg_res.json()["phone"], "9876543210")
            self.assertNotIn("password_hash", reg_res.json())

            dup_reg = client.post(
                "/api/v1/users/register",
                json={
                    "name": "Kiran Officer",
                    "email": "kiran@roads.gov.in",
                    "password": "secret123",
                    "role": "admin",
                },
            )
            self.assertEqual(dup_reg.status_code, 409)

            bad_login = client.post(
                "/api/v1/users/login",
                json={"identifier": "Kiran Officer", "password": "wrong"},
            )
            self.assertEqual(bad_login.status_code, 401)

            ok_login = client.post(
                "/api/v1/users/login",
                json={"identifier": "Kiran Officer", "password": "secret123"},
            )
            self.assertEqual(ok_login.status_code, 200)
            self.assertEqual(ok_login.json()["email"], "kiran@roads.gov.in")

            users_list = client.get("/api/v1/users")
            self.assertEqual(users_list.status_code, 200)
            self.assertGreaterEqual(len(users_list.json()), 2)

            promote_res = client.patch(
                "/api/v1/users/user-123/role",
                json={"role": "admin"},
            )
            self.assertEqual(promote_res.status_code, 200)
            self.assertEqual(promote_res.json()["role"], "admin")
            self.assertEqual(
                client.patch("/api/v1/users/missing-uid/role", json={"role": "admin"}).status_code,
                404,
            )

            del_usr = client.delete("/api/v1/users/user-123")
            self.assertEqual(del_usr.status_code, 200)
            self.assertTrue(del_usr.json()["deleted"])
            self.assertEqual(client.delete("/api/v1/users/user-123").status_code, 404)

            jpg = _sample_jpg_bytes()
            det_res = client.post(
                "/api/v1/detect/image",
                files={"file": ("road.jpg", jpg, "image/jpeg")},
                data={
                    "auto_report": "true",
                    "latitude": "17.385044",
                    "longitude": "78.486671",
                    "user_id": "user-123",
                    "user_name": "Alex Driver",
                    "address": "MG Road, Hyderabad",
                },
            )
            self.assertEqual(det_res.status_code, 200)
            payload = det_res.json()
            self.assertTrue(payload["damage_detected"])
            self.assertEqual(payload["overall_severity"], "High")
            self.assertTrue(payload["report_created"])
            self.assertFalse(payload["is_duplicate"])
            report_id = payload["report"]["id"]

            frame_res = client.post(
                "/api/v1/detect/frame",
                files={"file": ("frame.jpg", jpg, "image/jpeg")},
                data={
                    "auto_report": "true",
                    "latitude": "17.385050",
                    "longitude": "78.486675",
                    "user_id": "user-123",
                },
            )
            self.assertEqual(frame_res.status_code, 200)
            frame_payload = frame_res.json()
            self.assertFalse(frame_payload["report_created"])
            self.assertTrue(frame_payload["is_duplicate"])
            self.assertEqual(frame_payload["duplicate_of_report_id"], report_id)

            patch_res = client.patch(
                f"/api/v1/reports/{report_id}/status",
                json={"status": "Repaired", "admin_notes": "Patched by crew #4"},
            )
            self.assertEqual(patch_res.status_code, 200)
            self.assertEqual(patch_res.json()["status"], "Repaired")

            stats_res = client.get("/api/v1/reports/stats")
            self.assertEqual(stats_res.status_code, 200)
            stats = stats_res.json()
            self.assertEqual(stats["total_reports"], 1)
            self.assertEqual(stats["repaired_reports"], 1)
            self.assertEqual(stats["pending_reports"], 0)

            fb_res = client.post(
                "/api/v1/feedback",
                files={"file": ("bad_road.jpg", jpg, "image/jpeg")},
                data={
                    "place_name": "Kukatpally Y Junction",
                    "road_condition": "Road Not Good / Potholes",
                    "severity": "High",
                    "comments": "Road is not good in this place, many potholes.",
                    "latitude": "17.484900",
                    "longitude": "78.413800",
                    "user_id": "user-123",
                    "user_name": "Alex Driver",
                    "user_phone": "9123456789",
                    "also_add_to_map": "true",
                },
            )
            self.assertEqual(fb_res.status_code, 200)
            fb_payload = fb_res.json()
            self.assertTrue(fb_payload["created"])
            self.assertEqual(fb_payload["feedback"]["place_name"], "Kukatpally Y Junction")
            self.assertEqual(fb_payload["feedback"]["user_phone"], "9123456789")
            self.assertTrue(fb_payload["feedback"]["image_url"])
            self.assertIsNotNone(fb_payload["linked_report"])

            fb_list = client.get("/api/v1/feedback")
            self.assertEqual(fb_list.status_code, 200)
            self.assertEqual(len(fb_list.json()), 1)

            fb_id = fb_payload["feedback"]["id"]
            del_fb = client.delete(f"/api/v1/feedback/{fb_id}")
            self.assertEqual(del_fb.status_code, 200)
            self.assertTrue(del_fb.json()["deleted"])
            self.assertEqual(len(client.get("/api/v1/feedback").json()), 0)

            del_rep = client.delete(f"/api/v1/reports/{report_id}")
            self.assertEqual(del_rep.status_code, 200)
            self.assertTrue(del_rep.json()["deleted"])
            self.assertEqual(client.delete(f"/api/v1/reports/{report_id}").status_code, 404)

    def test_missing_model_returns_503_instead_of_fake_detections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            test_settings = Settings(
                yolo_model_path=tmp_path / "nonexistent_road_model.pt",
                use_local_store_fallback=True,
                local_data_dir=tmp_path / "data",
                allow_base_model_pipeline_test=False,
            )
            repo = ReportRepository(test_settings)
            detector = RoadDamageDetector(model_path=test_settings.yolo_model_path)
            app = create_app(detector=detector, repository=repo)
            client = TestClient(app)

            res = client.post(
                "/api/v1/detect/image",
                files={"file": ("road.jpg", _sample_jpg_bytes(), "image/jpeg")},
                data={"auto_report": "false"},
            )
            self.assertEqual(res.status_code, 503)
            self.assertIn("Trained road damage model not found", res.json()["detail"])


if __name__ == "__main__":
    unittest.main()
