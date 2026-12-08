"""User profile and role synchronization routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.firebase_service import ReportRepository
from app.schemas import (
    UserLoginIn,
    UserProfileIn,
    UserProfileOut,
    UserRegisterIn,
    UserRoleUpdateIn,
)

router = APIRouter(prefix="/api/v1/users", tags=["users"])


def get_repository(request: Request) -> ReportRepository:
    return request.app.state.repository


@router.post("/register", response_model=UserProfileOut)
def register_user(payload: UserRegisterIn, request: Request) -> UserProfileOut:
    repo = get_repository(request)
    try:
        record = repo.register_user(
            name=payload.name,
            email=payload.email,
            password=payload.password,
            role=payload.role,
            phone=payload.phone,
            department=payload.department,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return UserProfileOut(**record)


@router.post("/login", response_model=UserProfileOut)
def login_user(payload: UserLoginIn, request: Request) -> UserProfileOut:
    repo = get_repository(request)
    try:
        record = repo.authenticate_user(
            identifier=payload.identifier,
            password=payload.password,
        )
    except LookupError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    if record is None:
        raise HTTPException(
            status_code=401,
            detail="Password mismatch. Please check your password and try again.",
        )
    return UserProfileOut(**record)


@router.get("", response_model=list[UserProfileOut])
def list_users(request: Request) -> list[UserProfileOut]:
    repo = get_repository(request)
    return [UserProfileOut(**u) for u in repo.list_users()]


@router.patch("/{uid}/role", response_model=UserProfileOut)
def update_user_role(
    uid: str,
    payload: UserRoleUpdateIn,
    request: Request,
) -> UserProfileOut:
    repo = get_repository(request)
    updated = repo.update_user_role(uid=uid, role=payload.role)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"User '{uid}' not found.")
    return UserProfileOut(**updated)


@router.delete("/{uid}")
def delete_user(uid: str, request: Request) -> dict:
    repo = get_repository(request)
    if not repo.delete_user(uid):
        raise HTTPException(status_code=404, detail=f"User '{uid}' not found.")
    return {"deleted": True, "uid": uid}


@router.post("/profile", response_model=UserProfileOut)
def upsert_profile(payload: UserProfileIn, request: Request) -> UserProfileOut:
    repo = get_repository(request)
    record = repo.upsert_user_profile(payload.model_dump())
    return UserProfileOut(**record)


@router.get("/{uid}", response_model=UserProfileOut)
def get_profile(uid: str, request: Request) -> UserProfileOut:
    repo = get_repository(request)
    record = repo.get_user_profile(uid)
    if record is None:
        raise HTTPException(status_code=404, detail="User profile not found.")
    return UserProfileOut(**record)
