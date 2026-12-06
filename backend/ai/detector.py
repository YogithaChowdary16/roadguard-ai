"""YOLO11 road damage detector wrapper for FastAPI inference."""

from __future__ import annotations

import base64
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

# Ensure Ultralytics writes config inside a writable workspace directory.
_DEFAULT_YOLO_CFG_DIR = Path(__file__).resolve().parent.parent / ".yolo_config"
_DEFAULT_YOLO_CFG_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("YOLO_CONFIG_DIR", str(_DEFAULT_YOLO_CFG_DIR))

import cv2
import numpy as np
from ultralytics import YOLO

from ai.road_validator import RoadSurfaceValidator
from ai.severity import (
    DetectionMetrics,
    SeverityLevel,
    classify_overall_severity,
    classify_single_detection_severity,
    compute_box_area_ratio,
)

# Canonical mapping from common RDD2022 / Roboflow class labels to user-friendly labels.
CLASS_DISPLAY_NAMES: dict[str, str] = {
    "d00": "Longitudinal Crack",
    "longitudinal": "Longitudinal Crack",
    "longitudinal_crack": "Longitudinal Crack",
    "d10": "Transverse Crack",
    "transverse": "Transverse Crack",
    "transverse_crack": "Transverse Crack",
    "d20": "Alligator Crack",
    "alligator": "Alligator Crack",
    "alligator_crack": "Alligator Crack",
    "block": "Block Crack",
    "block_crack": "Block Crack",
    "edge": "Edge Crack",
    "edge_crack": "Edge Crack",
    "d40": "Pothole",
    "pothole": "Pothole",
    "potholes": "Pothole",
    "crack": "Road Crack",
    "cracks": "Road Crack",
    "damaged_surface": "Damaged Road Surface",
    "road_damage": "Damaged Road Surface",
}

SEVERITY_BGR_COLORS: dict[SeverityLevel, tuple[int, int, int]] = {
    "Low": (246, 189, 56),     # Light blue / cyan
    "Medium": (0, 165, 255),   # Amber
    "High": (60, 60, 239),     # Red
}


class ModelNotConfiguredError(RuntimeError):
    """Raised when YOLO inference is requested without a configured model weights file."""


@dataclass
class DetectionBox:
    class_id: int
    raw_class_name: str
    damage_type: str
    confidence: float
    bbox_xyxy: list[float]
    normalized_xyxy: list[float]
    area_ratio: float
    severity: SeverityLevel
    severity_score: float


@dataclass
class InferenceResult:
    detections: list[DetectionBox]
    overall_severity: SeverityLevel
    overall_severity_score: float
    primary_damage_type: Optional[str]
    image_width: int
    image_height: int
    inference_ms: float
    model_name: str
    road_detected: bool = True
    status_message: str = "Road surface verified."
    annotated_image_bytes: Optional[bytes] = None

    def annotated_image_base64(self) -> Optional[str]:
        if not self.annotated_image_bytes:
            return None
        return base64.b64encode(self.annotated_image_bytes).decode("ascii")


def normalize_damage_class(raw_name: str) -> str:
    key = raw_name.strip().lower().replace(" ", "_").replace("-", "_")
    if key in CLASS_DISPLAY_NAMES:
        return CLASS_DISPLAY_NAMES[key]
    return raw_name.replace("_", " ").strip().title()


class RoadDamageDetector:
    """Thread-safe lazy loader and inference runner for YOLO11 road damage detection."""

    def __init__(
        self,
        model_path: str | Path,
        conf_threshold: float = 0.35,
        iou_threshold: float = 0.45,
        image_size: int = 640,
        allow_base_model_test: bool = False,
    ) -> None:
        self.model_path = Path(model_path)
        self.conf_threshold = conf_threshold
        self.iou_threshold = iou_threshold
        self.image_size = image_size
        self.allow_base_model_test = allow_base_model_test
        self._model: Optional[YOLO] = None
        self._loaded_source: Optional[str] = None
        self._load_error: Optional[str] = None
        context_weights = self.model_path.parent / "yolo11n_context.pt"
        self.road_validator = RoadSurfaceValidator(context_model_path=context_weights)

    def load(self) -> bool:
        """Attempt to load the configured YOLO11 weights."""
        if self._model is not None:
            return True

        if self.model_path.exists():
            try:
                self._model = YOLO(str(self.model_path))
                self._loaded_source = str(self.model_path)
                self._load_error = None
                return True
            except Exception as exc:  # pragma: no cover - defensive load guard
                self._load_error = f"Failed to load YOLO weights at {self.model_path}: {exc}"
                return False

        if self.allow_base_model_test:
            try:
                self._model = YOLO("yolo11n.pt")
                self._loaded_source = "yolo11n.pt (pipeline-test mode)"
                self._load_error = None
                return True
            except Exception as exc:  # pragma: no cover
                self._load_error = f"Failed to load base yolo11n.pt: {exc}"
                return False

        self._load_error = (
            f"Trained road damage model not found at '{self.model_path}'. "
            "Train a YOLO11 road-damage model with ai/train_road_damage.py or place "
            "your trained road_damage_yolo11n.pt weights at that path."
        )
        return False

    def status(self) -> dict[str, Any]:
        class_names: dict[int, str] = {}
        if self._model is not None and getattr(self._model, "names", None):
            class_names = {int(k): str(v) for k, v in self._model.names.items()}
        return {
            "model_loaded": self._model is not None,
            "weights_present": self.model_path.exists(),
            "model_path": str(self.model_path),
            "loaded_source": self._loaded_source,
            "confidence_threshold": self.conf_threshold,
            "iou_threshold": self.iou_threshold,
            "image_size": self.image_size,
            "classes": class_names,
            "error": self._load_error,
        }

    def predict_bytes(
        self,
        image_bytes: bytes,
        conf_threshold: Optional[float] = None,
        draw_annotations: bool = True,
    ) -> InferenceResult:
        """Decode raw image bytes and run real YOLO11 object detection."""
        if not self.load():
            raise ModelNotConfiguredError(
                self._load_error or "YOLO11 model is not configured."
            )

        np_arr = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("Uploaded file could not be decoded as a valid image.")

        return self.predict_ndarray(
            frame=frame,
            conf_threshold=conf_threshold,
            draw_annotations=draw_annotations,
        )

    def predict_ndarray(
        self,
        frame: np.ndarray,
        conf_threshold: Optional[float] = None,
        draw_annotations: bool = True,
    ) -> InferenceResult:
        """Run YOLO11 inference on an OpenCV BGR image array."""
        if not self.load() or self._model is None:
            raise ModelNotConfiguredError(
                self._load_error or "YOLO11 model is not configured."
            )

        img_h, img_w = frame.shape[:2]
        effective_conf = (
            conf_threshold if conf_threshold is not None else self.conf_threshold
        )

        started = time.perf_counter()
        surface_check = self.road_validator.validate_surface(frame)
        if not surface_check.is_road:
            annotated_bytes: Optional[bytes] = None
            if draw_annotations:
                ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
                if ok:
                    annotated_bytes = encoded.tobytes()
            return InferenceResult(
                detections=[],
                overall_severity="Low",
                overall_severity_score=0.0,
                primary_damage_type=None,
                image_width=img_w,
                image_height=img_h,
                inference_ms=round((time.perf_counter() - started) * 1000.0, 2),
                model_name=self._loaded_source or str(self.model_path),
                road_detected=False,
                status_message=surface_check.reason,
                annotated_image_bytes=annotated_bytes,
            )

        results = self._model.predict(
            source=frame,
            conf=effective_conf,
            iou=self.iou_threshold,
            imgsz=self.image_size,
            verbose=False,
        )
        inference_ms = (time.perf_counter() - started) * 1000.0

        detections: list[DetectionBox] = []
        severity_inputs: list[DetectionMetrics] = []
        names_map = getattr(self._model, "names", {}) or {}

        if results:
            result = results[0]
            boxes = result.boxes
            if boxes is not None and len(boxes) > 0:
                xyxy_list = boxes.xyxy.cpu().tolist()
                conf_list = boxes.conf.cpu().tolist()
                cls_list = boxes.cls.cpu().tolist()

                for xyxy, conf_val, cls_val in zip(xyxy_list, conf_list, cls_list):
                    cls_id = int(cls_val)
                    raw_name = str(names_map.get(cls_id, f"class_{cls_id}"))
                    damage_type = normalize_damage_class(raw_name)
                    x1, y1, x2, y2 = [float(v) for v in xyxy]
                    area_ratio = compute_box_area_ratio((x1, y1, x2, y2), img_w, img_h)
                    severity, score = classify_single_detection_severity(
                        damage_type=damage_type,
                        confidence=float(conf_val),
                        area_ratio=area_ratio,
                    )
                    detections.append(
                        DetectionBox(
                            class_id=cls_id,
                            raw_class_name=raw_name,
                            damage_type=damage_type,
                            confidence=round(float(conf_val), 4),
                            bbox_xyxy=[round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)],
                            normalized_xyxy=[
                                round(x1 / img_w, 4) if img_w else 0.0,
                                round(y1 / img_h, 4) if img_h else 0.0,
                                round(x2 / img_w, 4) if img_w else 0.0,
                                round(y2 / img_h, 4) if img_h else 0.0,
                            ],
                            area_ratio=round(area_ratio, 5),
                            severity=severity,
                            severity_score=score,
                        )
                    )
                    severity_inputs.append(
                        DetectionMetrics(
                            damage_type=damage_type,
                            confidence=float(conf_val),
                            area_ratio=area_ratio,
                        )
                    )

        max_conf = max((d.confidence for d in detections), default=0.0)
        context_check = self.road_validator.validate(
            frame,
            has_confident_damage=max_conf >= 0.45,
        )
        if not context_check.is_road:
            annotated_bytes: Optional[bytes] = None
            if draw_annotations:
                ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
                if ok:
                    annotated_bytes = encoded.tobytes()
            return InferenceResult(
                detections=[],
                overall_severity="Low",
                overall_severity_score=0.0,
                primary_damage_type=None,
                image_width=img_w,
                image_height=img_h,
                inference_ms=round((time.perf_counter() - started) * 1000.0, 2),
                model_name=self._loaded_source or str(self.model_path),
                road_detected=False,
                status_message=context_check.reason,
                annotated_image_bytes=annotated_bytes,
            )

        overall_severity, overall_score = classify_overall_severity(severity_inputs)
        primary_damage = None
        road_detected = True
        status_message = "Clean road surface: no damage detected."

        if detections:
            best = max(detections, key=lambda d: (d.severity_score, d.confidence))
            primary_damage = best.damage_type
            status_message = f"Detected {len(detections)} road damage region(s)."

        annotated_bytes: Optional[bytes] = None
        if draw_annotations:
            annotated = self._draw_boxes(frame.copy(), detections)
            ok, encoded = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 90])
            if ok:
                annotated_bytes = encoded.tobytes()

        return InferenceResult(
            detections=detections,
            overall_severity=overall_severity,
            overall_severity_score=overall_score,
            primary_damage_type=primary_damage,
            image_width=img_w,
            image_height=img_h,
            inference_ms=round(inference_ms, 2),
            model_name=self._loaded_source or str(self.model_path),
            road_detected=road_detected,
            status_message=status_message,
            annotated_image_bytes=annotated_bytes,
        )

    @staticmethod
    def _draw_boxes(frame: np.ndarray, detections: list[DetectionBox]) -> np.ndarray:
        for det in detections:
            x1, y1, x2, y2 = [int(round(v)) for v in det.bbox_xyxy]
            color = SEVERITY_BGR_COLORS.get(det.severity, (246, 189, 56))
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 3)

            label = f"{det.damage_type} {det.confidence * 100:.1f}% ({det.severity})"
            (tw, th), baseline = cv2.getTextSize(
                label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2
            )
            top_y = max(y1, th + baseline + 8)
            cv2.rectangle(
                frame,
                (x1, top_y - th - baseline - 8),
                (x1 + tw + 10, top_y),
                color,
                -1,
            )
            cv2.putText(
                frame,
                label,
                (x1 + 5, top_y - baseline - 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
        return frame
