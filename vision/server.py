"""CPU YOLO11 inference. Incoming images and predictions never go to disk here."""

from pathlib import Path
from io import BytesIO
import os, time, threading, hashlib
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps, UnidentifiedImageError
from fastapi import FastAPI, HTTPException, UploadFile

app = FastAPI(title="AquaLab | YOLO11 debris", version="3")
MODEL = Path(__file__).with_name("debris.onnx")
if (
    hashlib.sha256(MODEL.read_bytes()).hexdigest()
    != MODEL.with_suffix(".sha256").read_text().strip()
):
    raise RuntimeError("Unexpected model checksum")
opts = ort.SessionOptions()
opts.intra_op_num_threads = int(os.getenv("AQUALAB_CPU_THREADS", "2"))
opts.inter_op_num_threads = 1
opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
if os.getenv("AQUALAB_SMALL_VM") == "1":
    opts.enable_cpu_mem_arena = False
    opts.enable_mem_pattern = False
session = ort.InferenceSession(str(MODEL), opts, providers=["CPUExecutionProvider"])
labels = [
    "aluminium can",
    "carton",
    "paper",
    "plastic",
    "plastic bag",
    "plastic bottle",
    "plastic container",
    "plastic cup",
    "plastic packaging",
]
model_id = "YOLO11n-723ea5c0"
lock = threading.Lock()
threshold = float(os.getenv("CONFIDENCE", "0.35"))
assert 0 < threshold < 1


def nms(boxes, scores, ids):
    order = np.argsort(-scores)[:3000]
    keep = []
    while len(order) and len(keep) < 100:
        i = order[0]
        keep.append(i)
        rest = order[1:]
        a, b = boxes[i], boxes[rest]
        overlap = np.maximum(
            0, np.minimum(a[2:], b[:, 2:]) - np.maximum(a[:2], b[:, :2])
        ).prod(1)
        union = (a[2:] - a[:2]).prod() + (b[:, 2:] - b[:, :2]).prod(1) - overlap
        order = rest[(ids[rest] != ids[i]) | (overlap <= 0.5 * union)]
    return keep


def infer(raw):
    start = time.monotonic()
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as im:
            if im.width * im.height > 12000000:
                raise HTTPException(413, "Maximum 12 megapixels")
            image = ImageOps.exif_transpose(im).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(400, "Expected a valid JPEG, PNG or WebP")
    w, h = image.size
    scale = 416 / max(w, h)
    size = max(1, round(w * scale)), max(1, round(h * scale))
    dx, dy = (416 - size[0]) // 2, (416 - size[1]) // 2
    canvas = Image.new("RGB", (416, 416), (114, 114, 114))
    canvas.paste(image.resize(size, Image.Resampling.BILINEAR), (dx, dy))
    tensor = np.ascontiguousarray(
        np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255
    )
    pred = session.run(None, {session.get_inputs()[0].name: tensor})[0][0].T
    assert pred.shape[1] == 4 + len(labels)
    pred = pred[pred[:, 4:].max(1) >= threshold]
    scores = pred[:, 4:].max(1)
    ids = pred[:, 4:].argmax(1)
    half = pred[:, 2:4] / 2
    boxes = np.concatenate([pred[:, :2] - half, pred[:, :2] + half], axis=1)
    detections = []
    for i in nms(boxes, scores, ids):
        xy = ((boxes[i] - [dx, dy, dx, dy]) / scale).clip(0, [w, h, w, h])
        if xy[2] <= xy[0] or xy[3] <= xy[1]:
            continue
        detections.append(
            dict(
                class_id=int(ids[i]),
                label=labels[ids[i]],
                confidence=round(float(scores[i]), 5),
                xyxy=xy.round(1).tolist(),
            )
        )
    return dict(
        success=True,
        model=model_id,
        threshold=threshold,
        image_width=w,
        image_height=h,
        inference_time_ms=round(1000 * (time.monotonic() - start), 1),
        detections=detections,
        detection_count=len(detections),
    )


@app.get("/health")
def health():
    return {"model": model_id, "classes": labels, "device": "CPU", "ready": True}


@app.get("/classes")
def classes():
    return {"model": model_id, "classes": dict(enumerate(labels))}


@app.post("/predict")
def predict(file: UploadFile):
    raw = file.file.read(8388609)
    if len(raw) > 8388608:
        raise HTTPException(413, "Maximum 8 MiB")
    with lock:
        return infer(raw)
