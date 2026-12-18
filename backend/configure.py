"""Private, interactive setup. Secrets stay outside the source and the frontend."""

import os, json, getpass, tempfile, re
from pathlib import Path
import httpx
import firebase_admin
from firebase_admin import credentials, firestore
from dotenv import set_key

project = "aqua-b0d9e"
root = Path.home() / ".config" / "aqualab"
os.umask(0o077)
root.mkdir(parents=True, exist_ok=True)
print("AquaLab • Firebase project", project)
path = (
    Path(
        input("Absolute path to your Firebase Admin service account JSON: ")
        .strip()
        .strip("'\"")
    )
    .expanduser()
    .resolve()
)
if not path.is_file():
    raise SystemExit("No such file. Run setup again.")
if Path(__file__).resolve().parents[1] in path.parents:
    raise SystemExit("Move the Admin JSON outside AquaLab before continuing.")
try:
    cred = credentials.Certificate(str(path))
    if cred.project_id != project:
        raise SystemExit("Project mismatch. Use the service account for " + project)
    firebase_admin.initialize_app(cred, {"projectId": project})
    firestore.client().collection("surveys").document("station-connectivity-check").get(
        timeout=12, retry=None
    )
except Exception as e:
    raise SystemExit(
        "Firestore check failed ("
        + type(e).__name__
        + "). Check credentials, IAM, network and quota."
    )
print("Firestore default database read verified.")
key = getpass.getpass(
    "New Gemini API key (hidden, Enter for calculated reports only): "
).strip()
model = ""
if key:
    base = "https://generativelanguage.googleapis.com/v1beta/"
    headers = {"x-goog-api-key": key}
    try:
        with httpx.Client(headers=headers, trust_env=False, timeout=45) as c:
            listing = c.get(base + "models", params={"pageSize": 1000})
            listing.raise_for_status()
            names = [
                m["name"].split("/")[-1]
                for m in listing.json()["models"]
                if "generateContent" in m.get("supportedGenerationMethods", [])
                and "flash" in m["name"]
                and not any(
                    t in m["name"]
                    for t in ("image", "tts", "audio", "robotics", "live")
                )
            ]
            if not names:
                raise SystemExit("No Flash model found. Check Gemini access.")
            default = next(
                (
                    m
                    for m in (
                        "gemini-3.5-flash-lite",
                        "gemini-2.5-flash-lite",
                        "gemini-2.5-flash",
                        "gemini-flash-latest",
                    )
                    if m in names
                ),
                names[0],
            )
            print("Models available:", ", ".join(names))
            model = input(f"Model [{default}]: ").strip() or default
            if model not in names or not re.fullmatch(r"[\w.\-]+", model):
                raise SystemExit("Choose a listed model.")
            check = c.post(
                base + "models/" + model + ":generateContent",
                json={"contents": [{"parts": [{"text": "Reply with OK only."}]}]},
            )
            check.raise_for_status()
            if not check.json()["candidates"][0]["content"]["parts"]:
                raise ValueError()
            print("Gemini generation verified:", model)
    except httpx.HTTPStatusError as e:
        raise SystemExit(
            f"Gemini returned HTTP {e.response.status_code}. Check key, model and quota. Config unchanged."
        )
    except Exception as e:
        raise SystemExit(
            "Gemini connection failed (" + type(e).__name__ + "). Config unchanged."
        )
station = getpass.getpass(
    "Optional private station key (hidden, Enter for local testing only): "
).strip()
if station and (
    not station.isascii() or not station.isprintable() or len(station) < 20
):
    raise SystemExit("Use at least 20 printable ASCII characters for a station key.")
with tempfile.NamedTemporaryFile(dir=root, delete=False) as temp:
    name = temp.name
for k, v in dict(
    FIREBASE_PROJECT_ID=project,
    GOOGLE_APPLICATION_CREDENTIALS=str(path),
    GEMINI_API_KEY=key,
    GEMINI_MODEL=model,
    STATION_KEY=station,
    DEMO="false",
    YOLO_API_URL="http://127.0.0.1:8001",
).items():
    set_key(name, k, v)
os.chmod(name, 0o600)
os.replace(name, root / "station.env")
print(
    "Saved private configuration in ~/.config/aqualab/station.env. Start with bash start.sh live"
)
