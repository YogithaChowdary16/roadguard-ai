"""Pydantic request and response schemas for the RoadGuard AI API."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

SeverityLevel = Literal["Low", "Medium", "High"]
ReportStatus = Literal["Pending", "In Progress", "Repaired"]
UserRole = Literal["user", "admin"]


class DetectionBoxOut(BaseModel):
    class_id: int
    raw_class_name: str
    damage_type: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox_xyxy: list[float]
    normalized_xyxy: list[float]
    area_ratio: float
    severity: SeverityLevel
    severity_score: float


class DetectionResponse(BaseModel):
    road_detected: bool = True
    status_message: str = "Road surface verified."
    damage_detected: bool
    detection_count: int
    primary_damage_type: Optional[str] = None
    overall_severity: SeverityLevel
    overall_severity_score: float
    image_width: int
    image_height: int
    inference_ms: float
    model_name: str
    detections: list[DetectionBoxOut]
    annotated_image_base64: Optional[str] = None
    report_created: bool = False
    is_duplicate: bool = False
    duplicate_of_report_id: Optional[str] = None
    report: Optional["DamageReportOut"] = None


class DamageReportCreate(BaseModel):
    user_id: str = Field(..., min_length=1)
    user_name: str = Field(default="Field Reporter")
    user_email: str = Field(default="")
    damage_type: str = Field(..., min_length=1)
    confidence: float = Field(..., ge=0.0, le=1.0)
    severity: SeverityLevel
    severity_score: float = Field(default=0.5, ge=0.0, le=1.0)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    address: str = Field(default="")
    image_url: str = Field(default="")
    image_base64: Optional[str] = None
    detection_source: Literal["live_camera", "image_upload", "customer_feedback"] = "live_camera"
    detections: list[DetectionBoxOut] = Field(default_factory=list)
    notes: str = Field(default="")


class DamageReportOut(BaseModel):
    id: str
    user_id: str
    user_name: str
    user_email: str
    damage_type: str
    confidence: float
    severity: SeverityLevel
    severity_score: float
    latitude: float
    longitude: float
    address: str
    image_url: str
    status: ReportStatus
    detection_source: str
    detections: list[DetectionBoxOut] = Field(default_factory=list)
    notes: str = ""
    created_at: str
    updated_at: str


class CreateReportResult(BaseModel):
    created: bool
    is_duplicate: bool
    duplicate_of_report_id: Optional[str] = None
    message: str
    report: DamageReportOut


class ReportStatusUpdate(BaseModel):
    status: ReportStatus
    admin_notes: Optional[str] = None


class DashboardStatsOut(BaseModel):
    total_reports: int
    pending_reports: int
    in_progress_reports: int
    repaired_reports: int
    high_severity_reports: int
    medium_severity_reports: int
    low_severity_reports: int
    by_damage_type: dict[str, int]


class UserProfileIn(BaseModel):
    uid: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    email: str = Field(..., min_length=3)
    role: UserRole = "user"


class UserRegisterIn(BaseModel):
    name: str = Field(..., min_length=2)
    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=4)
    role: UserRole = "user"
    phone: str = Field(default="")
    department: str = Field(default="")


class UserLoginIn(BaseModel):
    identifier: str = Field(..., min_length=2)
    password: str = Field(..., min_length=1)


class UserProfileOut(BaseModel):
    uid: str
    name: str
    email: str
    role: UserRole
    phone: str = ""
    department: str = ""
    created_at: str


class UserRoleUpdateIn(BaseModel):
    role: UserRole


class CustomerFeedbackOut(BaseModel):
    id: str
    user_id: str
    user_name: str
    user_phone: str = ""
    user_email: str
    place_name: str
    road_condition: str
    severity: SeverityLevel
    comments: str
    latitude: float
    longitude: float
    image_url: str = ""
    linked_report_id: Optional[str] = None
    department: str = "Roads & Buildings (R&B)"
    sub_category: str = "Road Not Good / General"
    urgency_score: float = 0.6
    priority: str = "Medium"
    sla_hours: int = 72
    sla_deadline: str = ""
    matched_phrases: list[str] = Field(default_factory=list)
    ack_en: str = ""
    ack_te: str = ""
    is_duplicate: bool = False
    duplicate_of_id: Optional[str] = None
    created_at: str


class CreateFeedbackResult(BaseModel):
    created: bool
    message: str
    feedback: CustomerFeedbackOut
    linked_report: Optional[DamageReportOut] = None


DetectionResponse.model_rebuild()
