"""Firebase Firestore & Storage service with clean local JSON/file fallback."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ai.deduplication import find_duplicate_report
from ai.grievance_classifier import classify_grievance, find_duplicate_feedback
from app.config import Settings


class ReportRepository:
    """Persists road damage reports, images, and user profiles."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._firestore_client: Any = None
        self._storage_bucket: Any = None
        self._firebase_error: Optional[str] = None

        self._uploads_dir = settings.local_data_dir / "uploads"
        self._reports_file = settings.local_data_dir / "reports.json"
        self._users_file = settings.local_data_dir / "users.json"
        self._feedback_file = settings.local_data_dir / "feedback.json"

        self._init_firebase()
        if self._firestore_client is None and settings.use_local_store_fallback:
            settings.local_data_dir.mkdir(parents=True, exist_ok=True)
            self._uploads_dir.mkdir(parents=True, exist_ok=True)
            if not self._reports_file.exists():
                self._reports_file.write_text("[]", encoding="utf-8")
            if not self._users_file.exists():
                self._users_file.write_text("{}", encoding="utf-8")
            if not self._feedback_file.exists():
                self._feedback_file.write_text("[]", encoding="utf-8")

    def _init_firebase(self) -> None:
        creds_json = self.settings.firebase_credentials_json
        creds_path = self.settings.firebase_credentials_path
        if not creds_json and not creds_path:
            self._firebase_error = "FIREBASE_CREDENTIALS_PATH not configured; using local store fallback."
            return

        cred_file: Optional[Path] = Path(creds_path) if creds_path else None
        if not creds_json and cred_file is not None and not cred_file.exists():
            self._firebase_error = f"Firebase credentials file not found at {cred_file}; using local store fallback."
            return

        try:
            import firebase_admin
            from firebase_admin import credentials, firestore, storage

            if not firebase_admin._apps:
                if creds_json:
                    cred = credentials.Certificate(json.loads(creds_json))
                else:
                    cred = credentials.Certificate(str(cred_file))
                options = {}
                if self.settings.firebase_storage_bucket:
                    options["storageBucket"] = self.settings.firebase_storage_bucket
                firebase_admin.initialize_app(cred, options or None)

            self._firestore_client = firestore.client()
            if self.settings.firebase_storage_bucket:
                self._storage_bucket = storage.bucket()
            self._firebase_error = None
        except Exception as exc:  # pragma: no cover - external SDK error guard
            self._firebase_error = f"Firebase initialization failed: {exc}"

    @property
    def backend_mode(self) -> str:
        return "firebase" if self._firestore_client is not None else "local_fallback"

    def status(self) -> dict[str, Any]:
        return {
            "storage_mode": self.backend_mode,
            "firebase_connected": self._firestore_client is not None,
            "firebase_storage_connected": self._storage_bucket is not None,
            "note": self._firebase_error,
        }

    def _read_local_reports(self) -> list[dict[str, Any]]:
        if not self._reports_file.exists():
            return []
        try:
            data = json.loads(self._reports_file.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    def _write_local_reports(self, reports: list[dict[str, Any]]) -> None:
        self._reports_file.write_text(
            json.dumps(reports, indent=2), encoding="utf-8"
        )

    def _read_local_users(self) -> dict[str, dict[str, Any]]:
        if not self._users_file.exists():
            return {}
        try:
            data = json.loads(self._users_file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    def _write_local_users(self, users: dict[str, dict[str, Any]]) -> None:
        self._users_file.write_text(json.dumps(users, indent=2), encoding="utf-8")

    def _read_local_feedback(self) -> list[dict[str, Any]]:
        if not self._feedback_file.exists():
            return []
        try:
            data = json.loads(self._feedback_file.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    def _write_local_feedback(self, items: list[dict[str, Any]]) -> None:
        self._feedback_file.write_text(json.dumps(items, indent=2), encoding="utf-8")

    def save_image(
        self,
        image_bytes: bytes,
        filename_hint: str = "damage.jpg",
        base_url: str = "",
    ) -> str:
        """Store image in Firebase Storage or local uploads directory and return URL."""
        unique_name = f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}_{Path(filename_hint).name}"

        if self._storage_bucket is not None:
            blob = self._storage_bucket.blob(f"damage_reports/{unique_name}")
            blob.upload_from_string(image_bytes, content_type="image/jpeg")
            blob.make_public()
            return str(blob.public_url)

        self._uploads_dir.mkdir(parents=True, exist_ok=True)
        out_path = self._uploads_dir / unique_name
        out_path.write_bytes(image_bytes)
        prefix = base_url.rstrip("/")
        return f"{prefix}/uploads/{unique_name}" if prefix else f"/uploads/{unique_name}"

    def list_reports(
        self,
        user_id: Optional[str] = None,
        status: Optional[str] = None,
        severity: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        if self._firestore_client is not None:
            query = self._firestore_client.collection("road_damage_reports")
            if user_id:
                query = query.where("user_id", "==", user_id)
            docs = [doc.to_dict() | {"id": doc.id} for doc in query.stream()]
        else:
            with self._lock:
                docs = list(self._read_local_reports())
                if user_id:
                    docs = [r for r in docs if r.get("user_id") == user_id]

        if status:
            docs = [
                r for r in docs if str(r.get("status", "")).lower() == status.lower()
            ]
        if severity:
            docs = [
                r for r in docs if str(r.get("severity", "")).lower() == severity.lower()
            ]

        docs.sort(key=lambda r: str(r.get("created_at", "")), reverse=True)
        return docs

    def create_report_with_dedup(
        self,
        payload: dict[str, Any],
        base_url: str = "",
    ) -> dict[str, Any]:
        """Create a report unless an active report already exists for the same damage."""
        with self._lock:
            existing = self._list_all_unlocked()
            duplicate = find_duplicate_report(
                existing_reports=existing,
                latitude=float(payload["latitude"]),
                longitude=float(payload["longitude"]),
                damage_type=str(payload["damage_type"]),
                radius_meters=self.settings.duplicate_radius_meters,
                window_seconds=self.settings.duplicate_window_seconds,
            )
            if duplicate is not None:
                return {
                    "created": False,
                    "is_duplicate": True,
                    "duplicate_of_report_id": duplicate["id"],
                    "message": (
                        f"Duplicate prevented: active {duplicate.get('damage_type')} report "
                        f"({duplicate['id']}) already exists within "
                        f"{self.settings.duplicate_radius_meters:.0f}m."
                    ),
                    "report": duplicate,
                }

            image_url = str(payload.get("image_url") or "")
            image_b64 = payload.pop("image_base64", None)
            if not image_url and image_b64:
                raw_bytes = base64.b64decode(image_b64)
                image_url = self.save_image(raw_bytes, "captured_damage.jpg", base_url)

            now_iso = datetime.now(timezone.utc).isoformat()
            report_id = f"RPT-{uuid.uuid4().hex[:10].upper()}"
            record = {
                "id": report_id,
                "user_id": payload["user_id"],
                "user_name": payload.get("user_name") or "Field Reporter",
                "user_email": payload.get("user_email") or "",
                "damage_type": payload["damage_type"],
                "confidence": float(payload["confidence"]),
                "severity": payload["severity"],
                "severity_score": float(payload.get("severity_score", 0.5)),
                "latitude": float(payload["latitude"]),
                "longitude": float(payload["longitude"]),
                "address": payload.get("address") or "",
                "image_url": image_url,
                "status": "Pending",
                "detection_source": payload.get("detection_source", "live_camera"),
                "detections": payload.get("detections", []),
                "notes": payload.get("notes") or "",
                "created_at": now_iso,
                "updated_at": now_iso,
            }

            if self._firestore_client is not None:
                self._firestore_client.collection("road_damage_reports").document(
                    report_id
                ).set(record)
            else:
                reports = self._read_local_reports()
                reports.append(record)
                self._write_local_reports(reports)

            return {
                "created": True,
                "is_duplicate": False,
                "duplicate_of_report_id": None,
                "message": "Road damage report created successfully.",
                "report": record,
            }

    def _list_all_unlocked(self) -> list[dict[str, Any]]:
        if self._firestore_client is not None:
            return [
                doc.to_dict() | {"id": doc.id}
                for doc in self._firestore_client.collection("road_damage_reports").stream()
            ]
        return self._read_local_reports()

    def update_report_status(
        self,
        report_id: str,
        new_status: str,
        admin_notes: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            if self._firestore_client is not None:
                ref = self._firestore_client.collection("road_damage_reports").document(
                    report_id
                )
                snap = ref.get()
                if not snap.exists:
                    return None
                updates: dict[str, Any] = {
                    "status": new_status,
                    "updated_at": now_iso,
                }
                if admin_notes is not None:
                    updates["notes"] = admin_notes
                ref.update(updates)
                return (snap.to_dict() or {}) | updates | {"id": report_id}

            reports = self._read_local_reports()
            for idx, item in enumerate(reports):
                if item.get("id") == report_id:
                    item["status"] = new_status
                    item["updated_at"] = now_iso
                    if admin_notes is not None:
                        item["notes"] = admin_notes
                    reports[idx] = item
                    self._write_local_reports(reports)
                    return item
            return None

    def get_dashboard_stats(self) -> dict[str, Any]:
        reports = self.list_reports()
        by_damage: dict[str, int] = {}
        pending = in_progress = repaired = 0
        high = medium = low = 0

        for item in reports:
            st = str(item.get("status", "Pending"))
            if st == "Pending":
                pending += 1
            elif st == "In Progress":
                in_progress += 1
            elif st == "Repaired":
                repaired += 1

            sev = str(item.get("severity", "Low"))
            if sev == "High":
                high += 1
            elif sev == "Medium":
                medium += 1
            else:
                low += 1

            dtype = str(item.get("damage_type", "Unknown"))
            by_damage[dtype] = by_damage.get(dtype, 0) + 1

        return {
            "total_reports": len(reports),
            "pending_reports": pending,
            "in_progress_reports": in_progress,
            "repaired_reports": repaired,
            "high_severity_reports": high,
            "medium_severity_reports": medium,
            "low_severity_reports": low,
            "by_damage_type": by_damage,
        }

    def upsert_user_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            if self._firestore_client is not None:
                ref = self._firestore_client.collection("users").document(profile["uid"])
                snap = ref.get()
                existing = snap.to_dict() if snap.exists else {}
                record = {
                    "uid": profile["uid"],
                    "name": profile["name"],
                    "email": profile["email"],
                    "role": profile.get("role") or existing.get("role") or "user",
                    "created_at": existing.get("created_at") or now_iso,
                }
                ref.set(record, merge=True)
                return record

            users = self._read_local_users()
            existing = users.get(profile["uid"], {})
            record = {
                "uid": profile["uid"],
                "name": profile["name"],
                "email": profile["email"],
                "role": profile.get("role") or existing.get("role") or "user",
                "created_at": existing.get("created_at") or now_iso,
            }
            users[profile["uid"]] = record
            self._write_local_users(users)
            return record

    def get_user_profile(self, uid: str) -> Optional[dict[str, Any]]:
        if self._firestore_client is not None:
            snap = self._firestore_client.collection("users").document(uid).get()
            return self._public_user(snap.to_dict()) if snap.exists else None
        with self._lock:
            record = self._read_local_users().get(uid)
            return self._public_user(record) if record else None

    @staticmethod
    def _hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
        used_salt = salt or secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), used_salt.encode("utf-8"), 120_000
        ).hex()
        return used_salt, digest

    @staticmethod
    def _public_user(record: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
        if not record:
            return None
        return {
            "uid": record["uid"],
            "name": record["name"],
            "email": record["email"],
            "role": record.get("role", "user"),
            "phone": record.get("phone", ""),
            "department": record.get("department", ""),
            "created_at": record.get("created_at", ""),
        }

    def register_user(
        self,
        name: str,
        email: str,
        password: str,
        role: str = "user",
        phone: str = "",
        department: str = "",
    ) -> dict[str, Any]:
        norm_email = email.strip().lower()
        clean_name = name.strip()
        clean_phone = phone.strip()
        clean_dept = department.strip()
        now_iso = datetime.now(timezone.utc).isoformat()
        salt, pw_hash = self._hash_password(password)

        with self._lock:
            if self._firestore_client is not None:
                users_ref = self._firestore_client.collection("users")
                existing = list(users_ref.where("email", "==", norm_email).limit(1).stream())
                if existing:
                    raise ValueError("An account with this email already exists. Please login.")
                uid = f"usr-{uuid.uuid4().hex[:10]}"
                record = {
                    "uid": uid,
                    "name": clean_name,
                    "email": norm_email,
                    "role": role,
                    "phone": clean_phone,
                    "department": clean_dept,
                    "password_salt": salt,
                    "password_hash": pw_hash,
                    "created_at": now_iso,
                }
                users_ref.document(uid).set(record)
                return self._public_user(record)  # type: ignore[return-value]

            users = self._read_local_users()
            for existing in users.values():
                if str(existing.get("email", "")).strip().lower() == norm_email:
                    raise ValueError("An account with this email already exists. Please login.")
            uid = f"usr-{uuid.uuid4().hex[:10]}"
            record = {
                "uid": uid,
                "name": clean_name,
                "email": norm_email,
                "role": role,
                "phone": clean_phone,
                "department": clean_dept,
                "password_salt": salt,
                "password_hash": pw_hash,
                "created_at": now_iso,
            }
            users[uid] = record
            self._write_local_users(users)
            return self._public_user(record)  # type: ignore[return-value]

    def authenticate_user(self, identifier: str, password: str) -> Optional[dict[str, Any]]:
        ident = identifier.strip().lower()
        with self._lock:
            if self._firestore_client is not None:
                candidates = [doc.to_dict() for doc in self._firestore_client.collection("users").stream()]
            else:
                candidates = list(self._read_local_users().values())

            matched_any = False
            for user in candidates:
                email_match = str(user.get("email", "")).strip().lower() == ident
                name_match = str(user.get("name", "")).strip().lower() == ident
                phone_match = bool(ident) and str(user.get("phone", "")).strip().lower() == ident
                if not (email_match or name_match or phone_match):
                    continue
                matched_any = True
                salt = str(user.get("password_salt", ""))
                stored_hash = str(user.get("password_hash", ""))
                if not salt or not stored_hash:
                    continue
                _, candidate_hash = self._hash_password(password, salt=salt)
                if hmac.compare_digest(candidate_hash, stored_hash):
                    return self._public_user(user)
            if not matched_any:
                raise LookupError("No account found for this name, email, or phone. Please Sign Up first.")
        return None

    def list_users(self) -> list[dict[str, Any]]:
        if self._firestore_client is not None:
            docs = [
                self._public_user(doc.to_dict() | {"uid": doc.id})
                for doc in self._firestore_client.collection("users").stream()
            ]
            users = [u for u in docs if u is not None]
        else:
            with self._lock:
                users = [
                    u
                    for u in (
                        self._public_user(rec)
                        for rec in self._read_local_users().values()
                    )
                    if u is not None
                ]
        users.sort(key=lambda u: str(u.get("created_at", "")), reverse=True)
        return users

    def update_user_role(self, uid: str, role: str) -> Optional[dict[str, Any]]:
        with self._lock:
            if self._firestore_client is not None:
                ref = self._firestore_client.collection("users").document(uid)
                snap = ref.get()
                if not snap.exists:
                    return None
                ref.update({"role": role})
                updated = (snap.to_dict() or {}) | {"uid": uid, "role": role}
                return self._public_user(updated)

            users = self._read_local_users()
            if uid not in users:
                return None
            users[uid]["role"] = role
            self._write_local_users(users)
            return self._public_user(users[uid])

    def delete_user(self, uid: str) -> bool:
        with self._lock:
            if self._firestore_client is not None:
                ref = self._firestore_client.collection("users").document(uid)
                snap = ref.get()
                if not snap.exists:
                    return False
                ref.delete()
                return True

            users = self._read_local_users()
            if uid not in users:
                return False
            del users[uid]
            self._write_local_users(users)
            return True

    def create_feedback(
        self,
        payload: dict[str, Any],
        also_create_report: bool = True,
        base_url: str = "",
    ) -> dict[str, Any]:
        """Store customer road/civic grievance with smart department routing, SLA & duplicate check."""
        now_iso = datetime.now(timezone.utc).isoformat()
        feedback_id = f"FBK-{uuid.uuid4().hex[:10].upper()}"
        image_url = str(payload.get("image_url") or "")

        classification = classify_grievance(
            text=f"{payload['place_name']} {payload['comments']}",
            hint_condition=payload["road_condition"],
            severity_hint=payload["severity"],
        )

        existing_feedback = self.list_feedback()
        duplicate = find_duplicate_feedback(
            existing_items=existing_feedback,
            latitude=float(payload["latitude"]),
            longitude=float(payload["longitude"]),
            department=classification.department,
            place_name=payload["place_name"],
        )

        linked_report: Optional[dict[str, Any]] = None
        if also_create_report and duplicate is None:
            report_outcome = self.create_report_with_dedup(
                {
                    "user_id": payload["user_id"],
                    "user_name": payload.get("user_name") or "Citizen Reporter",
                    "user_email": payload.get("user_email") or "",
                    "damage_type": f"{classification.sub_category}",
                    "confidence": 1.0,
                    "severity": payload["severity"],
                    "severity_score": classification.urgency_score,
                    "latitude": float(payload["latitude"]),
                    "longitude": float(payload["longitude"]),
                    "address": payload["place_name"],
                    "image_url": image_url,
                    "detection_source": "customer_feedback",
                    "detections": [],
                    "notes": f"[{classification.department}] {payload['comments']}",
                },
                base_url=base_url,
            )
            linked_report = report_outcome["report"]

        record = {
            "id": feedback_id,
            "user_id": payload["user_id"],
            "user_name": payload.get("user_name") or "Citizen Reporter",
            "user_phone": payload.get("user_phone") or "",
            "user_email": payload.get("user_email") or "",
            "place_name": payload["place_name"],
            "road_condition": payload["road_condition"],
            "severity": payload["severity"],
            "comments": payload["comments"],
            "latitude": float(payload["latitude"]),
            "longitude": float(payload["longitude"]),
            "image_url": image_url,
            "linked_report_id": linked_report["id"] if linked_report else None,
            "department": classification.department,
            "sub_category": classification.sub_category,
            "urgency_score": classification.urgency_score,
            "priority": classification.priority,
            "sla_hours": classification.sla_hours,
            "sla_deadline": classification.sla_deadline,
            "matched_phrases": classification.matched_phrases,
            "ack_en": classification.ack_en,
            "ack_te": classification.ack_te,
            "is_duplicate": duplicate is not None,
            "duplicate_of_id": duplicate["id"] if duplicate else None,
            "created_at": now_iso,
        }

        with self._lock:
            if self._firestore_client is not None:
                self._firestore_client.collection("road_feedback").document(
                    feedback_id
                ).set(record)
            else:
                items = self._read_local_feedback()
                items.append(record)
                self._write_local_feedback(items)

        return {
            "created": True,
            "message": "Road feedback submitted successfully.",
            "feedback": record,
            "linked_report": linked_report,
        }

    def list_feedback(self) -> list[dict[str, Any]]:
        if self._firestore_client is not None:
            docs = [
                doc.to_dict() | {"id": doc.id}
                for doc in self._firestore_client.collection("road_feedback").stream()
            ]
        else:
            with self._lock:
                docs = list(self._read_local_feedback())
        docs.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
        return docs

    def get_feedback_sla_summary(self) -> dict[str, Any]:
        items = self.list_feedback()
        by_dept: dict[str, int] = {}
        by_priority: dict[str, int] = {}
        by_place: dict[str, int] = {}
        duplicates = 0

        for item in items:
            dept = str(item.get("department") or "Roads & Buildings (R&B)")
            prio = str(item.get("priority") or "Medium")
            place = str(item.get("place_name") or "").strip()
            by_dept[dept] = by_dept.get(dept, 0) + 1
            by_priority[prio] = by_priority.get(prio, 0) + 1
            if place:
                by_place[place] = by_place.get(place, 0) + 1
            if item.get("is_duplicate"):
                duplicates += 1

        top_hotspots = [
            {"place": p, "count": c}
            for p, c in sorted(by_place.items(), key=lambda x: x[1], reverse=True)[:5]
        ]
        return {
            "total_grievances": len(items),
            "duplicates_detected": duplicates,
            "by_department": by_dept,
            "by_priority": by_priority,
            "top_hotspots": top_hotspots,
        }

    def _cleanup_unreferenced_upload(
        self,
        image_url: str,
        remaining_reports: list[dict[str, Any]],
        remaining_feedback: list[dict[str, Any]],
    ) -> None:
        if not image_url or "/uploads/" not in image_url:
            return
        filename = Path(image_url.split("/uploads/", 1)[-1]).name
        if not filename:
            return
        still_used = any(
            Path(str(item.get("image_url", "")).split("/uploads/", 1)[-1]).name == filename
            for item in [*remaining_reports, *remaining_feedback]
            if "/uploads/" in str(item.get("image_url", ""))
        )
        if still_used:
            return
        candidate = self._uploads_dir / filename
        if candidate.is_file():
            candidate.unlink(missing_ok=True)

    def delete_report(self, report_id: str) -> bool:
        with self._lock:
            if self._firestore_client is not None:
                ref = self._firestore_client.collection("road_damage_reports").document(
                    report_id
                )
                snap = ref.get()
                if not snap.exists:
                    return False
                ref.delete()
                return True

            reports = self._read_local_reports()
            target = next((r for r in reports if r.get("id") == report_id), None)
            if target is None:
                return False
            remaining = [r for r in reports if r.get("id") != report_id]
            self._write_local_reports(remaining)
            self._cleanup_unreferenced_upload(
                str(target.get("image_url") or ""),
                remaining,
                self._read_local_feedback(),
            )
            return True

    def delete_feedback(self, feedback_id: str) -> bool:
        with self._lock:
            if self._firestore_client is not None:
                ref = self._firestore_client.collection("road_feedback").document(
                    feedback_id
                )
                snap = ref.get()
                if not snap.exists:
                    return False
                ref.delete()
                return True

            items = self._read_local_feedback()
            target = next((f for f in items if f.get("id") == feedback_id), None)
            if target is None:
                return False
            remaining = [f for f in items if f.get("id") != feedback_id]
            self._write_local_feedback(remaining)
            self._cleanup_unreferenced_upload(
                str(target.get("image_url") or ""),
                self._read_local_reports(),
                remaining,
            )
            return True
