"""Report submission, user listing, and admin dashboard routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile

from app.firebase_service import ReportRepository
from app.schemas import (
    CreateFeedbackResult,
    CreateReportResult,
    CustomerFeedbackOut,
    DamageReportCreate,
    DamageReportOut,
    DashboardStatsOut,
    ReportStatusUpdate,
    SeverityLevel,
)

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])
feedback_router = APIRouter(prefix="/api/v1/feedback", tags=["feedback"])


def get_repository(request: Request) -> ReportRepository:
    return request.app.state.repository


@router.post("", response_model=CreateReportResult)
def create_report(payload: DamageReportCreate, request: Request) -> CreateReportResult:
    """Create a road damage report with GPS duplicate suppression."""
    repo = get_repository(request)
    outcome = repo.create_report_with_dedup(
        payload.model_dump(),
        base_url=str(request.base_url),
    )
    return CreateReportResult(
        created=outcome["created"],
        is_duplicate=outcome["is_duplicate"],
        duplicate_of_report_id=outcome["duplicate_of_report_id"],
        message=outcome["message"],
        report=DamageReportOut(**outcome["report"]),
    )


@router.get("", response_model=list[DamageReportOut])
def list_reports(
    request: Request,
    user_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
) -> list[DamageReportOut]:
    """List road damage reports, filtered optionally by user, status, or severity."""
    repo = get_repository(request)
    items = repo.list_reports(user_id=user_id, status=status, severity=severity)
    return [DamageReportOut(**item) for item in items]


@router.get("/stats", response_model=DashboardStatsOut)
def get_stats(request: Request) -> DashboardStatsOut:
    """Return aggregate counts for the Admin Dashboard."""
    repo = get_repository(request)
    return DashboardStatsOut(**repo.get_dashboard_stats())


@router.patch("/{report_id}/status", response_model=DamageReportOut)
def update_status(
    report_id: str,
    payload: ReportStatusUpdate,
    request: Request,
) -> DamageReportOut:
    """Allow an admin to update report status (Pending, In Progress, Repaired)."""
    repo = get_repository(request)
    updated = repo.update_report_status(
        report_id=report_id,
        new_status=payload.status,
        admin_notes=payload.admin_notes,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' not found.")
    return DamageReportOut(**updated)


@router.delete("/{report_id}")
def delete_report(report_id: str, request: Request) -> dict:
    """Delete a road damage report and clean up its local uploaded image if unused."""
    repo = get_repository(request)
    if not repo.delete_report(report_id):
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' not found.")
    return {"deleted": True, "id": report_id}


@feedback_router.post("", response_model=CreateFeedbackResult)
async def submit_customer_feedback(
    request: Request,
    place_name: str = Form(...),
    road_condition: str = Form(default="Road Not Good"),
    severity: SeverityLevel = Form(default="High"),
    comments: str = Form(default="Road is not good in this place."),
    latitude: float = Form(default=17.385044),
    longitude: float = Form(default=78.486671),
    user_id: str = Form(default="web-user-001"),
    user_name: str = Form(default="Citizen Reporter"),
    user_phone: str = Form(default=""),
    user_email: str = Form(default=""),
    also_add_to_map: bool = Form(default=True),
    file: Optional[UploadFile] = File(default=None),
) -> CreateFeedbackResult:
    """Submit customer feedback about poor road conditions with an optional captured/uploaded photo."""
    clean_place = place_name.strip()
    if len(clean_place) < 2:
        raise HTTPException(status_code=400, detail="Please enter the place or road location.")

    repo = get_repository(request)
    image_url = ""
    if file is not None and file.filename:
        image_bytes = await file.read()
        if image_bytes:
            image_url = repo.save_image(
                image_bytes,
                filename_hint=file.filename or "feedback_road.jpg",
                base_url=str(request.base_url),
            )

    outcome = repo.create_feedback(
        {
            "user_id": user_id,
            "user_name": user_name.strip() or "Citizen Reporter",
            "user_phone": user_phone.strip(),
            "user_email": user_email.strip(),
            "place_name": clean_place,
            "road_condition": road_condition.strip() or "Road Not Good",
            "severity": severity,
            "comments": comments.strip() or "Road is not good in this place.",
            "latitude": latitude,
            "longitude": longitude,
            "image_url": image_url,
        },
        also_create_report=also_add_to_map,
        base_url=str(request.base_url),
    )
    linked = outcome["linked_report"]
    return CreateFeedbackResult(
        created=outcome["created"],
        message=outcome["message"],
        feedback=CustomerFeedbackOut(**outcome["feedback"]),
        linked_report=DamageReportOut(**linked) if linked else None,
    )


@feedback_router.get("", response_model=list[CustomerFeedbackOut])
def list_customer_feedback(
    request: Request,
    include_personal: bool = Query(default=False),
) -> list[CustomerFeedbackOut]:
    """List submitted citizen grievances (masking personal contact info on public views)."""
    repo = get_repository(request)
    items = repo.list_feedback()
    result: list[CustomerFeedbackOut] = []
    for item in items:
        clean = dict(item)
        if not include_personal:
            clean["user_phone"] = ""
            clean["user_email"] = ""
        result.append(CustomerFeedbackOut(**clean))
    return result


@feedback_router.get("/sla-summary")
def get_feedback_sla_summary(request: Request) -> dict:
    """Return department routing counts, priority breakdown, and recurring hotspots."""
    repo = get_repository(request)
    return repo.get_feedback_sla_summary()


@feedback_router.delete("/{feedback_id}")
def delete_customer_feedback(feedback_id: str, request: Request) -> dict:
    """Delete a customer feedback entry and clean up its local uploaded image if unused."""
    repo = get_repository(request)
    if not repo.delete_feedback(feedback_id):
        raise HTTPException(status_code=404, detail=f"Feedback '{feedback_id}' not found.")
    return {"deleted": True, "id": feedback_id}
