"""Model adapters. Only whitelisted prediction fields may leave this module."""

import asyncio
import base64
import math
import time
from io import BytesIO
from typing import Literal

import httpx
from fastapi import HTTPException
from PIL import Image, ImageOps
from app.core.config import settings

Mode = Literal["local", "cloud", "compare"]
Provider = Literal["local", "cloud"]


def check_mode(mode):
    if mode not in ("local", "cloud", "compare"):
        raise HTTPException(422, "Unknown detector")
    if mode != "local" and not settings.ROBOFLOW_API_KEY:
        raise HTTPException(
            409, "Set a Roboflow key and restart the station or select local YOLO11."
        )
    return mode


def category(label):
    # Keep the raw label. Material groupings are screening assumptions only.
    key = label.strip().lower().replace("_", " ").replace("-", " ")
    if key in {"biodegradable waste", "biodegradable", "paper"}:
        return "biodegradable"
    if key in {
        "non biodegradable waste",
        "non biodegradable",
        "can",
        "aluminium can",
        "aluminum can",
        "plastic",
        "plastic bottle",
        "plastic packaging",
        "plastic bag",
        "plastic container",
        "plastic cup",
    }:
        return "non-biodegradable"
    return "review"


def number(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError("Invalid prediction number")
    return v


def clean_object(obj, w, h, provider):
    if not isinstance(obj, dict):
        raise ValueError("Invalid prediction")
    name = next(
        (
            obj[k].strip()[:80]
            for k in ("label", "class_name", "class", "name")
            if isinstance(obj.get(k), str) and obj[k].strip()
        ),
        "Unclassified",
    )
    entry = dict(label=name, class_name=name, waste_category=category(name))
    if obj.get("class_id") is not None:
        entry["class_id"] = int(number(obj["class_id"]))
    if obj.get("confidence") is not None:
        score = number(obj["confidence"])
        if not 0 <= score <= 1:
            raise ValueError("Invalid confidence")
        entry["confidence"] = round(score, 5)
    box = obj.get("xyxy") or obj.get("bbox") or obj.get("box")
    if isinstance(box, dict):
        box = [box[k] for k in ("x1", "y1", "x2", "y2")]
    if (
        isinstance(box, list)
        and len(box) == 2
        and all(isinstance(v, list) for v in box)
    ):
        box = box[0] + box[1]
    if box is None and "x" in obj:
        x, y, bw, bh = (number(obj[k]) for k in ("x", "y", "width", "height"))
        box = [x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2]
    if not isinstance(box, list) or len(box) != 4:
        raise ValueError("Expected an object detection box")
    coords = [
        round(max(0, min(number(v), limit or 100000)), 2)
        for v, limit in zip(box, (w, h, w, h))
    ]
    if coords[2] <= coords[0] or coords[3] <= coords[1]:
        raise ValueError("Degenerate detection")
    if provider == "cloud" and (name == "Unclassified" or "confidence" not in entry):
        raise ValueError("Missing class or confidence")
    return {**entry, "xyxy": coords}


def normalize(raw, provider):
    items = raw["detections"]
    if (
        not isinstance(items, list)
        or len(items) > 100
        or raw["detection_count"] != len(items)
    ):
        raise ValueError("Invalid detection list")
    w, h = (int(number(raw.get(k) or 0)) for k in ("image_width", "image_height"))
    if min(w, h) < 0 or w * h > 12000000:
        raise ValueError("Invalid dimensions")
    result = dict(
        analyzed=True,
        provider=provider,
        model=str(raw.get("model") or provider)[:90],
        detection_count=len(items),
        image_width=w,
        image_height=h,
        detections=[clean_object(obj, w, h, provider) for obj in items],
    )
    for k in ("inference_time_ms", "threshold"):
        if raw.get(k) is not None:
            result[k] = number(raw[k])
    return result


def predictions(payload):
    # A named Workflow yields one output record per input image. Accept a renamed
    # detection block, but never interpret an unrelated or missing output as zero.
    outputs = payload["outputs"]
    if (
        not isinstance(outputs, list)
        or len(outputs) != 1
        or not isinstance(outputs[0], dict)
    ):
        raise ValueError("Expected one image result")
    out = outputs[0]
    if isinstance(out.get("predictions"), list):
        return out
    blocks = [
        v
        for v in out.values()
        if isinstance(v, dict) and isinstance(v.get("predictions"), list)
    ]
    if isinstance(out.get("predictions"), dict) and out["predictions"] in blocks:
        return out["predictions"]
    if len(blocks) == 1:
        return blocks[0]
    raise ValueError("Workflow needs a predictions output")


def cloud_image(data):
    # Re-encode oriented pixels only. Do not send EXIF (including camera GPS).
    try:
        with Image.open(BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as im:
            if im.width * im.height > 12000000:
                raise HTTPException(413, "Maximum 12 megapixels")
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            stream = BytesIO()
            rgb.save(stream, "JPEG", quality=94)
            return base64.b64encode(stream.getvalue()).decode("ascii"), rgb.size
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(400, "Cannot decode the photo")


async def analyze_one(data, mime, provider):
    who = "Roboflow Cloud" if provider == "cloud" else "Local YOLO11"
    try:
        if provider == "local" and settings.YOLO_API_URL == "embedded":
            from vision.server import infer, lock

            def run_local():
                with lock:
                    return infer(data)

            return normalize(await asyncio.to_thread(run_local), provider)
        async with httpx.AsyncClient(timeout=85, trust_env=False) as client:
            if provider == "local":
                res = await client.post(
                    settings.YOLO_API_URL.rstrip("/") + "/predict",
                    files={"file": ("capture", data, mime)},
                )
            else:
                encoded, (width, height) = await asyncio.to_thread(cloud_image, data)
                start = time.monotonic()
                res = await client.post(
                    f"https://serverless.roboflow.com/{settings.ROBOFLOW_WORKSPACE}/workflows/{settings.ROBOFLOW_WORKFLOW_ID}",
                    headers={"Authorization": "Bearer " + settings.ROBOFLOW_API_KEY},
                    json={
                        "inputs": {"image": {"type": "base64", "value": encoded}},
                        "use_cache": True,
                        "disable_sinks": True,
                    },
                )
            res.raise_for_status()
            raw = res.json()
            if provider == "local":
                if not isinstance(raw, dict) or raw.get("success") is not True:
                    raise ValueError("Unsuccessful prediction")
            else:
                block = predictions(raw)
                items = block["predictions"]
                dims = block.get("image") or {}
                raw = dict(
                    model=settings.ROBOFLOW_MODEL
                    or "Roboflow · " + settings.ROBOFLOW_WORKFLOW_ID,
                    detections=items,
                    detection_count=len(items),
                    image_width=dims.get("width", width),
                    image_height=dims.get("height", height),
                    inference_time_ms=round((time.monotonic() - start) * 1000, 1),
                )
            result = normalize(raw, provider)
            if provider == "cloud":
                result["workflow"] = settings.ROBOFLOW_WORKFLOW_ID
            return result
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        if code == 429:
            delay = exc.response.headers.get("Retry-After", "60")
            raise HTTPException(
                429,
                who + " rate limit. Wait before retrying.",
                headers={"Retry-After": delay},
            )
        if provider == "cloud" and code in (401, 403, 404):
            raise HTTPException(
                502,
                f"Roboflow HTTP {code}. Check the private API key and workflow access.",
            )
        if provider == "local" and code in (400, 413, 422):
            raise HTTPException(code, "Check the file format and 12 MP limit.")
        raise HTTPException(502, f"{who} returned HTTP {code}")
    except httpx.RequestError:
        raise HTTPException(503, who + " unavailable. Check the service connection.")
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        raise HTTPException(
            502,
            who
            + " returned an invalid detection response. Check the predictions output.",
        )


async def predict(data, mime, mode="local"):
    check_mode(mode)
    if mode == "compare":
        # A comparison is committed only when both succeed. Never add both counts.
        results = await asyncio.gather(
            *(analyze_one(data, mime, p) for p in ("local", "cloud")),
            return_exceptions=True,
        )
        for item in results:
            if isinstance(item, BaseException):
                raise item
        main, other = results
        return dict(main, mode=mode, alternate=other)
    return dict(await analyze_one(data, mime, mode), mode=mode)
