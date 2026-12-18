"""Single-worker cloud entry point. Local launchers still use app.main."""

import asyncio
import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

os.environ.update(
    APP_ENV="production", DEBUG="false", DEMO="false", YOLO_API_URL="embedded",
    AQUALAB_CPU_THREADS="1", AQUALAB_SMALL_VM="1",
)
key = os.environ.get("STATION_KEY", "")
if not (len(key) >= 32 and key.isascii() and key.isprintable() and key == key.strip()):
    raise RuntimeError("Set a random STATION_KEY of at least 32 ASCII characters")
if not (os.getenv("FIREBASE_ADMIN_JSON") or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")):
    raise RuntimeError("Missing Firebase service account")

from app.main import app as api
from app.services import photos
from vision.server import model_id

photos.root()
web = Path(__file__).parent / "web"
app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
image_slot = asyncio.Semaphore(1)


@app.middleware("http")
async def protect(request: Request, call_next):
    path = request.url.path
    if path == "/" or path == "/health" or path.startswith("/assets/"):
        response = await call_next(request)
    elif path.startswith("/api/"):
        # The station middleware on the mounted app validates X-Station-Key.
        if request.method == "POST" and (path.endswith("/capture") or path.startswith("/api/detections/")):
            async with image_slot:
                response = await call_next(request)
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
    else:
        return JSONResponse({"detail": "Not found"}, status_code=404)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    # The dashboard must identify its origin to the map tile provider.
    response.headers["Referrer-Policy"] = (
        "strict-origin-when-cross-origin" if path == "/" else "no-referrer"
    )
    return response


@app.get("/")
def dashboard():
    return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/assets", StaticFiles(directory=web / "assets"))
app.mount("/", api)

if __name__ == "__main__":
    print(f"AquaLab ready with {model_id}", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "10000")),
                workers=1, access_log=False)
