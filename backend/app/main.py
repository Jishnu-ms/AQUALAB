from fastapi import FastAPI

from app.core.config import settings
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

app.include_router(router)


@app.middleware("http")
async def station(request, call_next):
    if settings.STATION_KEY and request.url.path.startswith("/api/"):
        if not compare_digest(
            request.headers.get("X-Station-Key", "").encode(),
            settings.STATION_KEY.encode(),
        ):
            return JSONResponse({"detail": "Invalid station key"}, 401)
    return await call_next(request)


if not settings.DEMO:
    from google.api_core.exceptions import ResourceExhausted

    @app.exception_handler(ResourceExhausted)
    async def exhausted(request, exc):
        return JSONResponse(
            {"detail": "Firestore quota exceeded"}, 429, headers={"Retry-After": "300"}
        )


from app.routers.capture import router as capture_router

app.include_router(capture_router)
