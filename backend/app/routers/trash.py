"""Station-only reversible trash and separately confirmed cleanup."""

from datetime import datetime, timezone
import json
from uuid import uuid4
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.core.firebase import db
from app.services import assignments, hosted_simulator, photos, previews, state
from .telemetry import recent

router = APIRouter(prefix="/api/surveys", tags=["Survey trash"])
_removing = set()


class TrashItem(BaseModel):
    trash_id: str


class Confirmation(TrashItem):
    confirm: str


def inactive(sid):
    if not photos.ID.fullmatch(sid):
        raise HTTPException(400, "Invalid survey ID")
    ref = db.collection("surveys").document(sid)
    doc = ref.get()
    if not doc.exists:
        raise HTTPException(404, "Survey not found")
    survey = doc.to_dict()
    execution = db.collection("survey_execution").document(sid).get().to_dict() or {}
    if any(x.get("status") in ("running", "paused") for x in (survey, execution)):
        raise HTTPException(409, "Stop or complete this survey first.")
    device_id = execution.get("device_id")
    if (
        device_id
        and (assignments.lookup(device_id, True).to_dict() or {}).get("survey_id")
        == sid
    ):
        raise HTTPException(409, "Wait for the device to confirm Stop.")
    if hosted_simulator.busy(sid) or sid in state.writing or sid in _removing:
        raise HTTPException(409, "Survey still processing. Try again when it finishes.")
    return ref, doc, survey


def clear_cache(sid):
    with state.locks:
        for cache in (
            state.last_status,
            state.known_surveys,
            state.last_write,
            state.routes,
            state.empty_commands,
        ):
            cache.pop(sid, None)
        state.invalidate(sid)
        for key in list(state.snapshots):
            if key[0] == sid:
                state.snapshots.pop(key, None)
        for key in list(photos._refs):
            if key[0] == sid:
                photos._refs.pop(key, None)
        for item in recent.copy():
            if item.get("survey_id") == sid:
                try:
                    recent.remove(item)
                except ValueError:
                    pass
    with previews.lock:
        cached = previews.cache.pop(sid, None)
        if cached:
            cached[-1].cancel()


@router.post("/{survey_id}/trash")
async def trash(survey_id: str):
    ref, doc, survey = inactive(survey_id)
    if survey.get("trash_id"):
        raise HTTPException(409, "Already in Trash. Reload surveys.")
    patch = dict(
        trash_id=uuid4().hex, trashed_at=datetime.now(timezone.utc), deleting=False
    )
    assignments.commit([(ref, doc, patch)])
    clear_cache(survey_id)
    return dict(survey_id=survey_id, name=survey.get("name"), **patch)


def check_item(sid, request):
    ref, doc, survey = inactive(sid)
    if not survey.get("trash_id") or survey["trash_id"] != request.trash_id:
        raise HTTPException(409, "Trash entry changed. Reload surveys.")
    return ref, doc, survey


@router.post("/{survey_id}/restore")
async def restore(survey_id: str, request: TrashItem):
    ref, doc, survey = check_item(survey_id, request)
    if survey.get("deleting"):
        raise HTTPException(409, "Permanent deletion started. Finish cleanup in Trash.")
    assignments.commit(
        [(ref, doc, dict(trash_id=None, trashed_at=None, deleting=False))]
    )
    return {"survey_id": survey_id}


def linked(collection, sid):
    return list(db.collection(collection).where("survey_id", "==", sid).stream())


def remove_docs(refs):
    if not hasattr(db, "batch"):
        for ref in refs:
            ref.delete()
        return
    for start in range(0, len(refs), 300):
        batch = db.batch()
        for ref in refs[start : start + 300]:
            batch.delete(ref)
        batch.commit()


@router.post("/{survey_id}/purge")
async def purge(survey_id: str, request: Confirmation):
    sid = survey_id
    if request.confirm != sid:
        raise HTTPException(400, "Type the exact survey ID to confirm deletion.")
    ref, doc, survey = check_item(sid, request)
    _removing.add(sid)
    try:
        readings = linked("readings", sid)
        commands = linked("boat_commands", sid)
        paths = set()
        for sample in readings:
            row = sample.to_dict()
            for path in (
                row.get("image_path"),
                row.get("original_image_path"),
                *(row.get("photo_versions") or []),
            ):
                if path:
                    photos.validate(sid, sample.id, path)
                    paths.add(path)
        if paths and not photos.settings.DEMO:
            await photos.check_bucket(force=True)
        # From this point on, an interrupted operation is retryable, never restorable.
        assignments.commit([(ref, doc, {"deleting": True})])
        clear_cache(sid)
        if photos.settings.DEMO:
            for path in paths:
                photos.local(path).unlink(missing_ok=True)
        else:
            ordered = sorted(paths)
            for i in range(0, len(ordered), 100):
                await photos.call(
                    "DELETE",
                    "object/" + photos.settings.SUPABASE_BUCKET,
                    json.dumps({"prefixes": ordered[i : i + 100]}).encode(),
                    "application/json",
                )
        children = [db.collection("readings").document(x.id) for x in readings]
        children.extend(db.collection("boat_commands").document(x.id) for x in commands)
        remove_docs(children)
        remove_docs(
            [
                db.collection("survey_execution").document(sid),
                db.collection("boat_status").document(sid),
                ref,
            ]
        )
        clear_cache(sid)
        return {"survey_id": sid, "readings": len(readings), "photos": len(paths)}
    finally:
        _removing.discard(sid)
