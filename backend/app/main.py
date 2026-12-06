"""FastAPI entry point for the AI-Based Road Damage Detection and Reporting System."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from ai.detector import RoadDamageDetector
from app.config import settings
from app.firebase_service import ReportRepository
from app.routes import auth, detection, reports


def create_app(
    detector: RoadDamageDetector | None = None,
    repository: ReportRepository | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.detector.load()
        yield

    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Real-time YOLO11 Road Damage Detection and Reporting API",
        lifespan=lifespan,
    )

    cors_origins = list(settings.cors_origins)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=cors_origins != ["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.detector = detector or RoadDamageDetector(
        model_path=settings.yolo_model_path,
        conf_threshold=settings.yolo_confidence_threshold,
        iou_threshold=settings.yolo_iou_threshold,
        image_size=settings.yolo_image_size,
        allow_base_model_test=settings.allow_base_model_pipeline_test,
    )
    app.state.repository = repository or ReportRepository(settings)

    uploads_dir = settings.local_data_dir / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")

    app.include_router(detection.router)
    app.include_router(reports.router)
    app.include_router(reports.feedback_router)
    app.include_router(auth.router)

    web_index = Path(__file__).resolve().parent / "web" / "index.html"

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def web_app() -> HTMLResponse:
        return HTMLResponse(web_index.read_text(encoding="utf-8"))

    @app.get("/config.js", include_in_schema=False)
    def web_config() -> Response:
        return Response(
            content='window.ROADGUARD_API_BASE = "";\n',
            media_type="application/javascript",
        )

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            '<rect width="64" height="64" rx="14" fill="#0A192F"/>'
            '<path d="M22 10h20l10 44H12z" fill="#334155"/>'
            '<path d="M30 14h4v10h-4zm0 16h4v10h-4zm0 16h4v6h-4z" fill="#FACC15"/>'
            '</svg>'
        )
        return Response(content=svg, media_type="image/svg+xml")

    @app.get("/health", tags=["system"])
    def health() -> dict:
        return {
            "status": "ok",
            "app_name": settings.app_name,
            "model": app.state.detector.status(),
            "storage": app.state.repository.status(),
        }

    return app


app = create_app()
