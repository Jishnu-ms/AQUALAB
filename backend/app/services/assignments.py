"""Single-station device state. Persist assignments, coalesce presence traffic."""

from datetime import datetime, timezone
from hashlib import sha256
from hmac import compare_digest
from typing import Literal

from cachetools import TTLCache
from fastapi import HTTPException
from google.api_core.exceptions import AlreadyExists, FailedPrecondition, Aborted
from app.core.firebase import db

DeviceId = Literal["boat-01", "sim-01"]
devices = db.collection("devices")
# Only touched on the station's single async event loop. Do not let UI polls
# or repeated device requests translate to a Firestore read per request.
_cache = TTLCache(maxsize=2, ttl=20)
_presence = {}
IDLE = dict(
    status="idle",
    survey_id=None,
    run_id=None,
    accepted_at=None,
    command_id=None,
    command=None,
    acknowledged=False,
    issued_at=None,
    mode=None,
)


def now():
    return datetime.now(timezone.utc)


def digest(value):
    return sha256(value.encode()).hexdigest()


def lookup(device_id, fresh=False):
    if fresh or device_id not in _cache:
        _cache[device_id] = devices.document(device_id).get()
    return _cache[device_id]


def authenticate(device_id, key):
    if not key or len(key) > 128:
        raise HTTPException(401, "Missing device key")
    record = lookup(device_id).to_dict() or {}
    if not compare_digest(record.get("key_hash", ""), digest(key)):
        raise HTTPException(401, "Invalid device key")
    return record


def view(device_id, record):
    info = {k: record.get(k, v) for k, v in IDLE.items()}
    seen = _presence.get(device_id, {})
    stamp = seen.get("last_seen") or record.get("last_seen")
    info.update(
        device_id=device_id,
        paired=bool(record.get("key_hash")),
        online=bool(stamp and 0 <= (now() - stamp).total_seconds() < 45),
        last_seen=stamp,
        battery_percentage=seen.get("battery_percentage"),
        gps_status=seen.get("gps_status"),
    )
    if (
        info["status"] == "assigned"
        and (now() - info["issued_at"]).total_seconds() > 90
    ):
        info["status"] = "expired"
    return info


def heartbeat(device_id, record, data):
    stamp = now()
    _presence[device_id] = {**data, "last_seen": stamp}
    if (
        not record.get("last_seen")
        or (stamp - record["last_seen"]).total_seconds() >= 60
    ):
        devices.document(device_id).update({"last_seen": stamp})
        _cache.pop(device_id, None)
    return view(device_id, record)


def commit(changes, device_id=None):
    """Compare-and-set all touched documents together, including the boat lock.
    Each item is a (reference, original snapshot or None for create, patch).
    """
    try:
        if not hasattr(db, "batch"):  # In-memory demo, no await during mutations.
            for ref, snap, patch in changes:
                if snap and snap.exists:
                    ref.update(patch)
                else:
                    ref.set(patch)
            return
        batch = db.batch()
        for ref, snap, patch in changes:
            if snap and snap.exists:
                batch.update(
                    ref,
                    patch,
                    option=db.write_option(last_update_time=snap.update_time),
                )
            else:
                batch.create(ref, patch)
        batch.commit()
    except (FailedPrecondition, AlreadyExists, Aborted):
        raise HTTPException(409, "Mission changed. Refresh and check the assignment.")
    finally:
        if device_id:
            _cache.pop(device_id, None)


def pair(device_id, key, rotate):
    snap = lookup(device_id, True)
    state = snap.to_dict() or {}
    if snap.exists and not rotate:
        raise HTTPException(409, "Device already paired. Refresh the station.")
    if state.get("run_id") and state.get("status") != "stopping":
        raise HTTPException(409, "Stop the mission before replacing its key.")
    commit(
        [
            (
                devices.document(device_id),
                snap,
                {
                    **IDLE,
                    "device_id": device_id,
                    "key_hash": digest(key),
                    "last_seen": None,
                },
            )
        ],
        device_id,
    )
    _presence.pop(device_id, None)


def change_device(changes, device_id, sid, execution, action, cmd_id, mode):
    snap = lookup(device_id, True)
    state = snap.to_dict() or {}
    run = execution["run_id"]
    if action == "start":
        if state.get("run_id"):
            raise HTTPException(409, "Device busy. Finish or stop its previous survey.")
        if not view(device_id, state)["online"]:
            raise HTTPException(
                409, "Wait for a fresh device heartbeat before starting."
            )
        update = dict(**IDLE)
        update.update(survey_id=sid, run_id=run, status="assigned", mode=mode)
    else:
        if (state.get("survey_id"), state.get("run_id")) != (sid, run):
            raise HTTPException(409, "Assignment no longer matches this run.")
        if action != "stop" and (
            not state.get("accepted_at") or not state.get("acknowledged")
        ):
            raise HTTPException(
                409, "Wait for device acknowledgement or stop this run."
            )
        update = {"status": "stopping" if action == "stop" else execution["status"]}
    update.update(
        command=action, command_id=cmd_id, acknowledged=False, issued_at=now()
    )
    if action == "stop" and not state.get("acknowledged") and state.get("command_id"):
        prior = db.collection("boat_commands").document(state["command_id"])
        previous = prior.get()
        if previous.exists:
            changes.append((prior, previous, {"status": "cancelled"}))
    if action == "stop" and not state.get("accepted_at"):
        # An unaccepted assignment never authorized movement.
        update = IDLE
    changes.append((devices.document(device_id), snap, update))
    return update is not IDLE


def accept(device_id, run, command_id, key):
    snap = lookup(device_id, True)
    state = authenticate(device_id, key)
    if state.get("run_id") != run or state.get("command_id") != command_id:
        raise HTTPException(409, "Stale command. Read the current assignment.")
    if state.get("acknowledged"):
        return view(device_id, state)
    action = state["command"]
    update = {"acknowledged": True}
    if action == "start":
        if view(device_id, state)["status"] == "expired":
            raise HTTPException(
                409, "Start expired. Stop and start again at the station."
            )
        update.update(status="running", accepted_at=now())
    elif action == "stop":
        update = IDLE
    ref = db.collection("boat_commands").document(command_id)
    command = ref.get()
    if not command.exists:
        raise HTTPException(409, "Command no longer exists")
    commit(
        [
            (devices.document(device_id), snap, update),
            (
                ref,
                command,
                {
                    "status": "completed" if action == "stop" else "received",
                    "acknowledged_at": now(),
                },
            ),
        ],
        device_id,
    )
    return view(device_id, {**state, **update})


def release(changes, sid, execution):
    device_id = execution.get("device_id")
    if device_id:
        snap = lookup(device_id, True)
        state = snap.to_dict() or {}
        if (state.get("survey_id"), state.get("run_id")) != (sid, execution["run_id"]):
            raise HTTPException(409, "Stale assignment")
        changes.append((devices.document(device_id), snap, IDLE))
    commit(changes, device_id)
