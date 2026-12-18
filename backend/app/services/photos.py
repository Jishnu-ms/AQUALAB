"""Station-only photo archive. Firestore contains immutable object keys, never image data."""

import asyncio
from hashlib import sha256
from pathlib import Path
import re
import tempfile
from time import monotonic
import httpx
from cachetools import TTLCache
from fastapi import HTTPException
from app.core.config import settings
from app.services.state import locks

EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MIME = {v: k for k, v in EXT.items()}
ID = re.compile(r"[a-zA-Z0-9_-]{1,128}")
MAX = 8388608
# A bounded cache populated from records already read for the dashboard and PDF.
_refs = TTLCache(maxsize=6000, ttl=900)
_demo = None
_checked = None
_gate = asyncio.Semaphore(4)


def root():
    url = settings.SUPABASE_URL.rstrip("/")
    bucket = settings.SUPABASE_BUCKET
    key = settings.SUPABASE_SERVICE_KEY
    if (
        not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", url)
        or not ID.fullmatch(bucket)
        or not (key.startswith("sb_secret_") or key.startswith("eyJ"))
        or not key.isascii()
        or not key.isprintable()
        or " " in key
    ):
        raise HTTPException(
            503,
            "Photo archive needs a Supabase project URL, private bucket and backend key. Run bash storage.sh, then restart.",
        )
    return url + "/storage/v1/", bucket, key


async def call(method, path, data=None, mime=None, extra=None):
    base, _, key = root()
    headers = {"apikey": key}
    if key.startswith("eyJ"):
        headers["Authorization"] = "Bearer " + key
    if mime:
        headers["Content-Type"] = mime
    headers.update(extra or {})
    try:
        async with _gate:
            async with httpx.AsyncClient(
                trust_env=False, timeout=20, follow_redirects=False
            ) as client:
                r = await client.request(
                    method, base + path, headers=headers, content=data
                )
    except httpx.HTTPError:
        raise HTTPException(
            503, "Photo storage is unreachable. Check the project URL and network."
        ) from None
    if r.status_code == 429:
        raise HTTPException(
            429,
            "Supabase storage rate limit. Retry later.",
            headers={"Retry-After": "60"},
        )
    if r.status_code in (401, 403):
        raise HTTPException(
            503, "Supabase access denied. Check the station's secret key."
        )
    if r.status_code == 413:
        raise HTTPException(
            413, "Supabase rejected the file size. Check the bucket limit."
        )
    if not r.is_success:
        raise HTTPException(
            502,
            f"Supabase Storage returned HTTP {r.status_code}. Check the bucket, object, file limits and key.",
        )
    return r


async def check_bucket(force=False):
    global _checked
    base, bucket, key = root()
    identity = (base, bucket, sha256(key.encode()).hexdigest())
    if not force and _checked and _checked[0] == identity and _checked[1] > monotonic():
        return
    r = await call("GET", "bucket/" + bucket)
    try:
        b = r.json()
    except ValueError:
        raise HTTPException(502, "Invalid Supabase bucket response.") from None
    if (
        not isinstance(b, dict)
        or b.get("public") is not False
        or b.get("name") != bucket
    ):
        raise HTTPException(503, "Choose a private Supabase bucket for AquaLab.")
    _checked = (identity, monotonic() + 300)


def validate(sid, sample, path):
    if (
        not ID.fullmatch(sid)
        or not ID.fullmatch(sample)
        or not isinstance(path, str)
        or not path.startswith(f"{sid}/{sample}/")
        or not re.fullmatch(
            r"[a-f0-9]{64}\.(jpg|png|webp)", path[len(sid) + len(sample) + 2 :]
        )
    ):
        raise HTTPException(400, "Invalid photo reference")
    return MIME[path.rsplit(".", 1)[1]]


def local(path):
    global _demo
    if _demo is None:
        _demo = tempfile.TemporaryDirectory(prefix="aqualab-demo-")
    return Path(_demo.name) / path


async def store(sid, sample, raw, mime):
    path = f"{sid}/{sample}/{sha256(raw).hexdigest()}.{EXT[mime]}"
    validate(sid, sample, path)
    if settings.DEMO:
        f = local(path)
        f.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(f.write_bytes, raw)
    else:
        await check_bucket()
        # Identical retries write the same bytes at the same key. Other photos
        # can never overwrite the original or an earlier report's image.
        await call(
            "POST",
            f"object/{settings.SUPABASE_BUCKET}/{path}",
            raw,
            mime,
            {"x-upsert": "true", "Cache-Control": "no-store"},
        )
    return path


async def load(sid, sample, path):
    mime = validate(sid, sample, path)
    if settings.DEMO:
        try:
            data = await asyncio.to_thread(local(path).read_bytes)
        except FileNotFoundError:
            raise HTTPException(
                404, "This demo session no longer has that photo."
            ) from None
    else:
        await check_bucket()
        data = (
            await call("GET", f"object/authenticated/{settings.SUPABASE_BUCKET}/{path}")
        ).content
    if len(data) > MAX or not path.endswith(
        "/" + sha256(data).hexdigest() + "." + EXT[mime]
    ):
        raise HTTPException(502, "Archived image integrity check failed.")
    return data, mime


def index(row):
    sid, sample = row.get("survey_id"), row.get("sample_id")
    revision = (row.get("detection_results") or {}).get("analysis_id")
    path = row.get("image_path")
    if sid and sample and revision and path:
        with locks:
            _refs[(sid, sample)] = (
                revision,
                path,
                row.get("original_image_path") or path,
            )
    return dict(
        image_uploaded=bool(path),
        has_original=bool(path and row.get("original_image_path", path) != path),
    )


def resolve(sid, sample, revision, original=False):
    if not ID.fullmatch(sid) or not ID.fullmatch(sample) or not ID.fullmatch(revision):
        raise HTTPException(400, "Invalid photo identifiers")
    with locks:
        meta = _refs.get((sid, sample))
    if not meta:
        from app.core.firebase import db, decode

        row = decode(db.collection("readings").document(sample).get().to_dict() or {})
        if row.get("survey_id") != sid:
            return None
        index(dict(row, sample_id=sample))
        with locks:
            meta = _refs.get((sid, sample))
    if not meta or meta[0] != revision:
        return None
    return meta[2] if original else meta[1]
