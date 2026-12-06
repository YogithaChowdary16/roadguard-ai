"""Road presence validator to distinguish clean roads from non-road images."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from ultralytics import YOLO

# COCO object classes that strongly indicate an indoor or non-road photo
# when no road damage or outdoor vehicle is detected.
NON_ROAD_COCO_CLASSES: frozenset[str] = frozenset(
    {
        "laptop",
        "mouse",
        "remote",
        "keyboard",
        "cell phone",
        "tv",
        "microwave",
        "oven",
        "toaster",
        "sink",
        "refrigerator",
        "book",
        "clock",
        "vase",
        "scissors",
        "teddy bear",
        "hair drier",
        "toothbrush",
        "bed",
        "couch",
        "dining table",
        "toilet",
        "chair",
        "potted plant",
        "bottle",
        "wine glass",
        "cup",
        "fork",
        "knife",
        "spoon",
        "bowl",
        "banana",
        "apple",
        "sandwich",
        "orange",
        "broccoli",
        "carrot",
        "hot dog",
        "pizza",
        "donut",
        "cake",
    }
)

CLOSEUP_SUBJECT_CLASSES: frozenset[str] = frozenset({"person", "cat", "dog"})

ROAD_VEHICLE_CLASSES: frozenset[str] = frozenset(
    {
        "car",
        "motorcycle",
        "bus",
        "truck",
        "bicycle",
        "traffic light",
        "stop sign",
    }
)


@dataclass(frozen=True)
class RoadValidationResult:
    is_road: bool
    reason: str
    road_surface_ratio: float


class RoadSurfaceValidator:
    """
    Verifies whether an image without detected road damage actually depicts a road.

    Combines paved-surface HSV/texture analysis in the lower road region with
    optional COCO object-context verification (rejecting indoor scenes, close-up
    portraits/pets, flat UI screenshots, and non-road surfaces).
    """

    def __init__(
        self,
        context_model_path: Optional[str | Path] = None,
        enable_context_model: bool = True,
    ) -> None:
        self.context_model_path = (
            Path(context_model_path) if context_model_path else None
        )
        self.enable_context_model = enable_context_model
        self._context_model: Optional[YOLO] = None
        self._context_attempted = False

    def _get_context_model(self) -> Optional[YOLO]:
        if not self.enable_context_model:
            return None
        if self._context_model is not None:
            return self._context_model
        if self._context_attempted:
            return None
        self._context_attempted = True

        if self.context_model_path and self.context_model_path.exists():
            try:
                self._context_model = YOLO(str(self.context_model_path))
                return self._context_model
            except Exception:
                return None
        return None

    def validate_surface(self, frame: np.ndarray) -> RoadValidationResult:
        """Fast OpenCV check rejecting blank, document/white, dark, or colorful non-road images."""
        if frame is None or frame.size == 0:
            return RoadValidationResult(
                is_road=False,
                reason="Empty image.",
                road_surface_ratio=0.0,
            )

        img_h, img_w = frame.shape[:2]
        if img_h < 32 or img_w < 32:
            return RoadValidationResult(
                is_road=False,
                reason="Image resolution too small to inspect road surface.",
                road_surface_ratio=0.0,
            )

        roi = frame[int(img_h * 0.35) :, :]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)

        sat = hsv[:, :, 1]
        val = hsv[:, :, 2]

        pavement_mask = (sat <= 85) & (val >= 22) & (val <= 215)
        pavement_ratio = float(np.mean(pavement_mask))

        very_bright_ratio = float(np.mean(val > 235))
        very_dark_ratio = float(np.mean(val < 20))
        colorful_ratio = float(np.mean(sat > 110))

        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        gray_std = float(np.std(gray))

        if gray_std < 6.0 or lap_var < 8.0:
            return RoadValidationResult(
                is_road=False,
                reason="Road Not Found: flat or featureless image detected.",
                road_surface_ratio=round(pavement_ratio, 4),
            )

        if very_bright_ratio > 0.55:
            return RoadValidationResult(
                is_road=False,
                reason="Road Not Found: bright white/document background detected.",
                road_surface_ratio=round(pavement_ratio, 4),
            )

        if very_dark_ratio > 0.78:
            return RoadValidationResult(
                is_road=False,
                reason="Road Not Found: frame is too dark to verify a road surface.",
                road_surface_ratio=round(pavement_ratio, 4),
            )

        if colorful_ratio > 0.45 or pavement_ratio < 0.24:
            return RoadValidationResult(
                is_road=False,
                reason="Road Not Found: image does not appear to contain a paved road surface.",
                road_surface_ratio=round(pavement_ratio, 4),
            )

        return RoadValidationResult(
            is_road=True,
            reason="Road surface verified.",
            road_surface_ratio=round(pavement_ratio, 4),
        )

    def validate(
        self,
        frame: np.ndarray,
        has_confident_damage: bool = False,
    ) -> RoadValidationResult:
        """Return whether `frame` depicts a road surface."""
        surface_check = self.validate_surface(frame)
        if not surface_check.is_road:
            return surface_check

        pavement_ratio = surface_check.road_surface_ratio
        if has_confident_damage and pavement_ratio >= 0.30:
            return RoadValidationResult(
                is_road=True,
                reason="Road damage and paved surface verified.",
                road_surface_ratio=pavement_ratio,
            )

        img_h, img_w = frame.shape[:2]
        has_road_vehicle = False
        ctx_model = self._get_context_model()
        if ctx_model is not None:
            results = ctx_model.predict(
                source=frame,
                conf=0.48,
                imgsz=416,
                verbose=False,
            )
            if results and results[0].boxes is not None and len(results[0].boxes) > 0:
                names = getattr(ctx_model, "names", {}) or {}
                xyxy_list = results[0].boxes.xyxy.cpu().tolist()
                cls_list = results[0].boxes.cls.cpu().tolist()

                non_road_hits: list[str] = []
                non_road_max_area = 0.0
                subject_max_area = 0.0
                subject_label = ""
                total_area = float(img_h * img_w)

                for xyxy, cls_val in zip(xyxy_list, cls_list):
                    label = str(names.get(int(cls_val), "")).lower()
                    x1, y1, x2, y2 = xyxy
                    box_area = max(0.0, x2 - x1) * max(0.0, y2 - y1) / total_area

                    if label in ROAD_VEHICLE_CLASSES:
                        has_road_vehicle = True
                    elif label in NON_ROAD_COCO_CLASSES:
                        non_road_hits.append(label)
                        non_road_max_area = max(non_road_max_area, box_area)
                    elif label in CLOSEUP_SUBJECT_CLASSES and box_area > subject_max_area:
                        subject_max_area = box_area
                        subject_label = label

                if (
                    non_road_hits
                    and not has_road_vehicle
                    and (len(non_road_hits) >= 2 or non_road_max_area >= 0.04)
                ):
                    return RoadValidationResult(
                        is_road=False,
                        reason=f"Road Not Found: non-road scene detected ({non_road_hits[0]}).",
                        road_surface_ratio=pavement_ratio,
                    )

                if subject_max_area >= 0.32 and not has_road_vehicle:
                    return RoadValidationResult(
                        is_road=False,
                        reason=f"Road Not Found: close-up {subject_label} detected instead of a road.",
                        road_surface_ratio=pavement_ratio,
                    )

        if has_road_vehicle and pavement_ratio >= 0.18:
            return RoadValidationResult(
                is_road=True,
                reason="Road environment verified (vehicles and paved surface detected).",
                road_surface_ratio=pavement_ratio,
            )

        if pavement_ratio < 0.32:
            return RoadValidationResult(
                is_road=False,
                reason="Road Not Found: image does not appear to contain a paved road surface.",
                road_surface_ratio=pavement_ratio,
            )

        return RoadValidationResult(
            is_road=True,
            reason="Road surface verified.",
            road_surface_ratio=pavement_ratio,
        )
