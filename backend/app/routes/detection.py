"""YOLO11 detection routes for image upload and live camera frame streaming."""

from __future__ import annotations

from dataclasses import asdict
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from ai.detector import ModelNotConfiguredError, RoadDamageDetector
from app.firebase_service import ReportRepository
from app.schemas import DamageReportOut, DetectionBoxOut, DetectionResponse

router = APIRouter(prefix="/api/v1", tags=["detection"])


def get_detector(request: Request) -> RoadDamageDetector:
    return request.app.state.detector


def get_repository(request: Request) -> ReportRepository:
    return request.app.state.repository


@router.get("/model/status")
def model_status(request: Request) -> dict:
    """Return YOLO11 model readiness, loaded weights path, and class labels."""
    detector = get_detector(request)
    return detector.status()


async def _run_detection_endpoint(
    request: Request,
    file: UploadFile,
    source: str,
    confidence: Optional[float],
    auto_report: bool,
    latitude: Optional[float],
    longitude: Optional[float],
    user_id: Optional[str],
    user_name: str,
    user_email: str,
    address: str,
    include_annotated_image: bool,
) -> DetectionResponse:
    detector = get_detector(request)
    repo = get_repository(request)

    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty.")

    try:
        result = detector.predict_bytes(
            image_bytes=image_bytes,
            conf_threshold=confidence,
            draw_annotations=include_annotated_image or auto_report,
        )
    except ModelNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    det_models = [DetectionBoxOut(**asdict(d)) for d in result.detections]

    report_created = False
    is_duplicate = False
    duplicate_id: Optional[str] = None
    created_report: Optional[DamageReportOut] = None

    if auto_report and result.detections:
        if latitude is None or longitude is None:
            raise HTTPException(
                status_code=400,
                detail="latitude and longitude are required when auto_report=true.",
            )
        if not user_id:
            raise HTTPException(
                status_code=400,
                detail="user_id is required when auto_report=true.",
            )

        best_det = max(result.detections, key=lambda d: (d.severity_score, d.confidence))
        bytes_to_save = result.annotated_image_bytes or image_bytes
        image_url = repo.save_image(
            bytes_to_save,
            filename_hint=file.filename or "road_damage.jpg",
            base_url=str(request.base_url),
        )

        report_outcome = repo.create_report_with_dedup(
            {
                "user_id": user_id,
                "user_name": user_name,
                "user_email": user_email,
                "damage_type": result.primary_damage_type or best_det.damage_type,
                "confidence": best_det.confidence,
                "severity": result.overall_severity,
                "severity_score": result.overall_severity_score,
                "latitude": latitude,
                "longitude": longitude,
                "address": address,
                "image_url": image_url,
                "detection_source": source,
                "detections": [d.model_dump() for d in det_models],
            },
            base_url=str(request.base_url),
        )
        report_created = report_outcome["created"]
        is_duplicate = report_outcome["is_duplicate"]
        duplicate_id = report_outcome["duplicate_of_report_id"]
        created_report = DamageReportOut(**report_outcome["report"])

    return DetectionResponse(
        road_detected=result.road_detected,
        status_message=result.status_message,
        damage_detected=len(det_models) > 0,
        detection_count=len(det_models),
        primary_damage_type=result.primary_damage_type,
        overall_severity=result.overall_severity,
        overall_severity_score=result.overall_severity_score,
        image_width=result.image_width,
        image_height=result.image_height,
        inference_ms=result.inference_ms,
        model_name=result.model_name,
        detections=det_models,
        annotated_image_base64=(
            result.annotated_image_base64() if include_annotated_image else None
        ),
        report_created=report_created,
        is_duplicate=is_duplicate,
        duplicate_of_report_id=duplicate_id,
        report=created_report,
    )


@router.post("/detect/image", response_model=DetectionResponse)
async def detect_uploaded_image(
    request: Request,
    file: UploadFile = File(...),
    confidence: Optional[float] = Form(default=None),
    auto_report: bool = Form(default=False),
    latitude: Optional[float] = Form(default=None),
    longitude: Optional[float] = Form(default=None),
    user_id: Optional[str] = Form(default=None),
    user_name: str = Form(default="Field Reporter"),
    user_email: str = Form(default=""),
    address: str = Form(default=""),
    include_annotated_image: bool = Form(default=True),
) -> DetectionResponse:
    """Run YOLO11 detection on an uploaded road photo and optionally auto-report."""
    return await _run_detection_endpoint(
        request=request,
        file=file,
        source="image_upload",
        confidence=confidence,
        auto_report=auto_report,
        latitude=latitude,
        longitude=longitude,
        user_id=user_id,
        user_name=user_name,
        user_email=user_email,
        address=address,
        include_annotated_image=include_annotated_image,
    )


@router.post("/detect/frame", response_model=DetectionResponse)
async def detect_live_frame(
    request: Request,
    file: UploadFile = File(...),
    confidence: Optional[float] = Form(default=None),
    auto_report: bool = Form(default=True),
    latitude: Optional[float] = Form(default=None),
    longitude: Optional[float] = Form(default=None),
    user_id: Optional[str] = Form(default=None),
    user_name: str = Form(default="Field Reporter"),
    user_email: str = Form(default=""),
    address: str = Form(default=""),
    include_annotated_image: bool = Form(default=False),
) -> DetectionResponse:
    """Run low-latency YOLO11 detection on a live camera frame."""
    return await _run_detection_endpoint(
        request=request,
        file=file,
        source="live_camera",
        confidence=confidence,
        auto_report=auto_report,
        latitude=latitude,
        longitude=longitude,
        user_id=user_id,
        user_name=user_name,
        user_email=user_email,
        address=address,
        include_annotated_image=include_annotated_image,
    )
