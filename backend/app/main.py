from fastapi import FastAPI

from app.core.config import settings
from app.services import assignments, hosted_simulator
from fastapi import HTTPException
from typing import get_args
from app.routers.surveys import router as surveys_router
from app.routers.telemetry import router as telemetry_router
from app.routers.routes import router as routes_router
from app.routers.commands import router as commands_router
from app.routers.detections import router as detections_router
from app.routers.dashboard import router as dashboard_router
from app.routers.boat import router as boat_router

app = FastAPI(
    title=settings.APP_NAME,
    description="Backend platform for the AI-Enabled Water Pollution Monitoring Boat",
    version="1.0.0",
)


@app.get("/")
async def root():
    return {
        "message": "Water Pollution Monitoring API",
        "status": "running",
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "hosted_frames": len(hosted_simulator.frames),
        "gemini": bool(settings.GEMINI_API_KEY),
        "roboflow": bool(settings.ROBOFLOW_API_KEY),
        "project": settings.FIREBASE_PROJECT_ID,
        "photos": "demo"
        if settings.DEMO
        else (
            "private"
            if settings.SUPABASE_URL and settings.SUPABASE_SERVICE_KEY
            else "unconfigured"
        ),
        "firebase": "demo" if settings.DEMO else "initialized",
    }


app.include_router(surveys_router)
app.include_router(telemetry_router)
app.include_router(routes_router)
app.include_router(commands_router)
app.include_router(detections_router)
app.include_router(dashboard_router)
app.include_router(boat_router)

from fastapi.responses import JSONResponse
from hmac import compare_digest
from app.routers.reports import router

from app.routers.aqua_ai import router as aqua_router

app.include_router(router)
app.include_router(aqua_router)


@app.middleware("http")
async def station(request, call_next):
    # Authenticate before FastAPI reads a multipart camera frame. Device
    # routes additionally verify run scope after parsing the request.
    if request.url.path.startswith("/api/devices/"):
        device = request.url.path.split("/")[3]
        if device not in get_args(assignments.DeviceId):
            return JSONResponse({"detail": "Unknown device"}, 404)
        try:
            assignments.authenticate(device, request.headers.get("X-Device-Key"))
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, exc.status_code)
        except ResourceExhausted as exc:
            return await exhausted(request, exc)
        return await call_next(request)
    if settings.STATION_KEY and request.url.path.startswith("/api/"):
        if not compare_digest(
            request.headers.get("X-Station-Key", "").encode(),
            settings.STATION_KEY.encode(),
        ):
            return JSONResponse({"detail": "Invalid station key"}, 401)
    return await call_next(request)


from google.api_core.exceptions import ResourceExhausted


@app.exception_handler(ResourceExhausted)
async def exhausted(request, exc):
    return JSONResponse(
        {"detail": "Firestore quota exceeded"}, 429, headers={"Retry-After": "300"}
    )


from app.routers.capture import router as capture_router

app.include_router(capture_router)

from app.routers.devices import station_router, device_router

app.include_router(station_router)
app.include_router(device_router)

from app.routers.trash import router as trash_router
app.include_router(trash_router)
