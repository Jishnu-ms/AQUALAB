from collections import Counter
from datetime import datetime, timezone
from statistics import mean, median
import json, math, httpx
from fastapi import APIRouter, HTTPException
from app.core.firebase import db, decode
from app.core.config import settings
from app.services import photos
from app.services.vision import category

router = APIRouter(prefix="/api/reports", tags=["Survey diagnostics"])
# Example project bands only. Replace with a reviewed site profile before field use.
PROFILE = {
    "ph": (
        6.5,
        8.5,
        "pH",
        "Recalibrate the probe and compare upstream and downstream pH near inflows.",
    ),
    "tds": (
        0,
        500,
        "ppm",
        "Trace dissolved inputs at drains and tributaries. Confirm conductivity and obtain a laboratory ion panel.",
    ),
    "turbidity": (
        0,
        5,
        "NTU",
        "Inspect sediment runoff and exposed banks. Review erosion controls and sediment traps.",
    ),
    "temperature": (
        20,
        32,
        "C",
        "Repeat at consistent depths and times. Compare shaded areas with warm inflows.",
    ),
}


def calculate(rows, route):
    stats = []
    steps = []
    flags = Counter()
    for key, (lo, hi, unit, action) in PROFILE.items():
        values = []
        hits = 0
        for i, r in enumerate(rows):
            x = r.get(key)
            if isinstance(x, (int, float)) and math.isfinite(x):
                values.append(x)
                if not lo <= x <= hi:
                    flags[i] += 1
                    hits += 1
        if hits:
            steps.append(action)
        stats.append(
            dict(
                metric=key,
                unit=unit,
                band=[lo, hi],
                valid=len(values),
                outside=hits,
                minimum=min(values),
                maximum=max(values),
                average=round(mean(values), 3),
                median=round(median(values), 3),
                score=round(100 * hits / len(values), 2),
            )
            if values
            else dict(
                metric=key, unit=unit, band=[lo, hi], valid=0, outside=0, score=None
            )
        )
    valid = sum(s["valid"] for s in stats)
    if not valid:
        raise HTTPException(422, "No usable measurements")
    analyzed = [r["detection_results"] for r in rows if r.get("detection_results")]
    objects = sum(d.get("detection_count", 0) for d in analyzed)
    if objects:
        steps.append(
            "Review detection results and verify debris in the field. Arrange collection, sorting and documented disposal with local waste services."
        )
    if not analyzed:
        steps.append(
            "No image results available. Inspect the survey area for floating debris before assigning cleanup crews."
        )
    planned = {p["sample_point_id"] for p in route.get("sampling_points", [])}
    matched = planned.intersection(r.get("planned_sample_point_id") for r in rows)
    return dict(
        samples=len(rows),
        sources=dict(Counter(r.get("source") or "unspecified" for r in rows)),
        valid=valid,
        missing=4 * len(rows) - valid,
        metrics=stats,
        flagged_samples=len(flags),
        combined=round(100 * sum(flags.values()) / valid, 2),
        images=len(analyzed),
        detections=objects,
        planned=len(planned),
        matched_ids=len(matched),
        priorities=[
            dict(
                sample_id=rows[i]["sample_id"],
                latitude=rows[i].get("latitude"),
                longitude=rows[i].get("longitude"),
                flags=n,
            )
            for i, n in flags.most_common(10)
        ],
        actions=[
            "First verify sensor calibration, sample sources and locations. Recheck priority points."
        ]
        + steps
        + [
            "After corrective work, repeat the route under comparable conditions and compare out-of-band rates. Escalate persistent anomalies for laboratory assessment."
        ],
    )


from threading import Lock
from pydantic import BaseModel, Field, model_validator
from uuid import uuid4
from app.services.state import reports, locks, snapshots
from time import monotonic


class Plan(BaseModel):
    debris_kg: float | None = Field(None, gt=0, le=1000000)
    crew: int | None = Field(None, ge=1, le=1000)
    kg_per_person_hour: float | None = Field(None, gt=0, le=10000)

    @model_validator(mode="after")
    def complete(self):
        if sum(v is not None for v in self.model_dump().values()) not in (0, 3):
            raise ValueError("Supply all three cleanup inputs or leave them blank")
        return self


prompt = """Write the interpretation section of a water quality field laboratory report in plain English, under 350 words. Use supplied measurements only. State whether data are simulated. Discuss pH, TDS, turbidity and temperature individually, the combined out-of-band rate and visual evidence separately. Distinguish severity from frequency. Discuss priority for debris removal versus source investigation, possible causes as hypotheses, actions by owner, estimated collection workload only if supplied, follow-up sampling and uncertainty. Do not give chemical dosing, claim regulatory compliance, infer pathogens, certify safety, predict recovery dates or convert detections to mass. Synthetic images, test fixtures and manually reassigned photos cannot establish site conditions. Give headings on separate lines without Markdown."""


def narrative(report, rows):
    global blocked_until
    if not settings.GEMINI_API_KEY and not settings.LLM_MODEL:
        return "AI disabled", ""
    if monotonic() < blocked_until:
        return "AI rate limited · calculated results available", ""
    payload = {
        k: v
        for k, v in report.items()
        if k not in ("priorities", "sources", "frame_sources", "classes")
    }
    payload["simulated_samples"] = report["sources"].get("simulator", 0)
    payload["hardware_samples"] = report["sources"].get("hardware", 0)
    payload["frame_sources"] = {
        source: count
        for source, count in report.get("frame_sources", {}).items()
        if source in ("camera", "synthetic", "fixture", "manual reanalysis", "unknown")
    }
    payload["waste_counts"] = {
        label: count
        for label, count in report.get("classes", {}).items()
        if label.lower()
        in {
            "non-biodegradable waste",
            "biodegradable waste",
            "carton",
            "can",
            "aluminium can",
            "aluminum can",
            "plastic",
            "plastic packaging",
            "plastic cup",
            "plastic bag",
            "plastic bottle",
            "plastic container",
            "bottle",
            "paper",
        }
    }
    if len(rows) <= 1500:
        payload["columns"] = ["pH", "TDS ppm", "turbidity NTU", "temperature C"]
        payload["values"] = [[r.get(k) for k in PROFILE] for r in rows]
    data = json.dumps(payload, allow_nan=False, separators=(",", ":"))
    try:
        if settings.GEMINI_API_KEY:
            model = settings.GEMINI_MODEL
            res = httpx.post(
                "https://generativelanguage.googleapis.com/v1beta/models/"
                + model
                + ":generateContent",
                headers={"x-goog-api-key": settings.GEMINI_API_KEY},
                timeout=75,
                trust_env=False,
                json={
                    "systemInstruction": {"parts": [{"text": prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": data}]}],
                    "generationConfig": {"temperature": 0.15, "maxOutputTokens": 4096},
                },
            )
            res.raise_for_status()
            candidate = res.json()["candidates"][0]
            if candidate.get("finishReason", "STOP") != "STOP":
                raise ValueError()
            text = "\n".join(
                part["text"]
                for part in candidate["content"]["parts"]
                if "text" in part and not part.get("thought")
            )
        else:
            model = settings.LLM_MODEL
            res = httpx.post(
                settings.LLM_URL,
                trust_env=False,
                timeout=75,
                headers={"Authorization": "Bearer " + settings.LLM_KEY}
                if settings.LLM_KEY
                else {},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": prompt},
                        {"role": "user", "content": data},
                    ],
                },
            )
            res.raise_for_status()
            text = res.json()["choices"][0]["message"]["content"]
        if text.strip():
            return model, text.strip()
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 429:
            blocked_until = monotonic() + 300
        return f"AI HTTP {e.response.status_code} · check model, key and quota", ""
    except (
        httpx.HTTPError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
    ):
        pass
    return "AI unavailable · calculated report only", ""


blocked_until = 0
generation_lock = Lock()


@router.post("/{survey_id}")
def generate(survey_id: str, plan: Plan | None = None):
    plan = plan or Plan()
    key = (survey_id, plan.model_dump_json())
    if not generation_lock.acquire(blocking=False):
        raise HTTPException(
            409, "A report is being generated. Try again when it finishes."
        )
    try:
        with locks:
            if key in reports:
                cached = reports[key]
                snapshots[survey_id, cached["assistant_id"]] = cached
                return cached
        survey = db.collection("surveys").document(survey_id).get()
        if not survey.exists or survey.to_dict().get("trash_id"):
            raise HTTPException(404, "Survey not found")
        rows = [
            dict(decode(d.to_dict()), sample_id=d.id)
            for d in db.collection("readings")
            .where("survey_id", "==", survey_id)
            .stream()
        ]
        if not rows:
            raise HTTPException(422, "Record at least one measurement first")
        rows.sort(key=lambda r: str(r.get("received_at", "")))
        info = decode(survey.to_dict())
        report = calculate(rows, info.get("route") or {})
        report["frame_sources"] = dict(
            Counter(
                "manual reanalysis"
                if (r.get("detection_results") or {}).get("manual_reanalysis")
                else r.get("frame_source", "unknown")
                for r in rows
                if r.get("detection_results")
            )
        )
        report["classes"] = dict(
            Counter(
                str(d.get("label") or d.get("class_name") or "Unclassified")
                for r in rows
                for d in (r.get("detection_results") or {}).get("detections", [])
            )
        )
        report["assessment"] = (
            "Verify debris in the field and prioritize collection where confirmed."
            if report["detections"]
            else "No confirmed removal workload. Inspect the site for missed debris."
        )
        report["assessment"] += " " + (
            "Investigate out-of-band readings before choosing remediation."
            if report["flagged_samples"]
            else "Continue monitoring. The four measurements alone cannot certify water quality."
        )
        report["workload"] = (
            "Duration unknown. Supply surveyed debris mass, crew size and collection rate. Water recovery time requires repeat measurements."
        )
        if plan.crew:
            t = plan.debris_kg / (plan.crew * plan.kg_per_person_hour)
            report["workload"] = (
                f"Estimated collection time {t:.2f} hours = {plan.debris_kg:g} kg / ({plan.crew} people x {plan.kg_per_person_hour:g} kg per person-hour). Operator assumptions exclude travel, sorting, disposal and water recovery."
            )
        report["actions"] = (
            ["Field lead | Before cleanup: " + report["actions"][0]]
            + report["actions"][1:]
            + [
                "Survey team | Repeat the same points after collection and review again in one week. Adjust timing to local conditions."
            ]
        )
        report["scope"] = (
            "All saved runs, including legacy and simulated readings. "
            + (
                "Per-point values and statistics prepared for AI."
                if len(rows) <= 1500
                else "AI uses full-survey statistics to limit input size."
            )
        )
        # Keep location, IDs and fine-grained predictions out of the Gemini payload.
        engine, text = narrative(report, rows)
        details, models, materials = [], {}, {}
        for i, row in enumerate(rows, 1):
            d = row.get("detection_results") or {}
            alt = d.get("alternate") or {}
            objects = d.get("detections", [])
            if d:
                model = d.get("model") or "Earlier model"
                rec = models.setdefault(model, dict(frames=0, objects=0))
                rec["frames"] += 1
                rec["objects"] += d.get("detection_count", 0)
            hits = []
            for o in objects:
                name = o.get("label") or o.get("class_name") or "Unclassified"
                conf = o.get("confidence")
                g = o.get("waste_category") or category(name)
                item = materials.setdefault(
                    name, dict(count=0, frames=set(), scores=[], group=g)
                )
                item["frames"].add(i)
                item["count"] += 1
                if isinstance(conf, (float, int)) and math.isfinite(conf):
                    item["scores"].append(conf)
                hits.append(dict(label=name, confidence=conf, xyxy=o.get("xyxy")))
            details.append(
                dict(
                    number=i,
                    **photos.index(row),
                    analysis_id=d.get("analysis_id"),
                    width=d.get("image_width"),
                    height=d.get("image_height"),
                    sample_id=row["sample_id"],
                    point=row.get("planned_sample_point_id") or "legacy",
                    time=str(row.get("timestamp", "")),
                    lat=row.get("latitude"),
                    lon=row.get("longitude"),
                    values=[row.get(k) for k in PROFILE],
                    objects=d.get("detection_count"),
                    detections=hits,
                    model=d.get("model"),
                    provider=d.get("provider"),
                    alternate_count=alt.get("detection_count"),
                    alternate_model=alt.get("model"),
                    frame="manual"
                    if d.get("manual_reanalysis")
                    else row.get("frame_source", "unknown"),
                )
            )
        report["models"] = models
        report["materials"] = [
            dict(
                label=label,
                count=m["count"],
                frames=len(m["frames"]),
                group=m["group"],
                confidence=round(mean(m["scores"]), 5) if m["scores"] else None,
            )
            for label, m in sorted(
                materials.items(), key=lambda pair: -pair[1]["count"]
            )
        ]
        report["positive_frames"] = sum(bool(r["objects"]) for r in details)
        result = dict(
            report,
            name=info["name"],
            boundary=info.get("boundary", []),
            survey_id=survey_id,
            assistant_id=uuid4().hex,
            engine=engine,
            narrative=text,
            details=details,
            generated=datetime.now(timezone.utc),
            first=str(rows[0]["timestamp"]),
            last=str(rows[-1]["timestamp"]),
        )
        with locks:
            snapshots[survey_id, result["assistant_id"]] = result
        if info.get("status") not in ("running", "paused") and (
            text or engine == "AI disabled"
        ):
            with locks:
                reports[key] = result
        return result
    finally:
        generation_lock.release()
