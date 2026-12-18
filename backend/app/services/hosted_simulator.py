"""One on-demand simulation in the single-worker station. No public device or polling."""

import asyncio
from datetime import datetime, timezone
from io import BytesIO
import json
import logging
import math
from pathlib import Path
import random
from time import monotonic

from fastapi import HTTPException
from starlette.datastructures import Headers, UploadFile

from app.core.firebase import db
from app.schemas.telemetry import BoatStatus
from app.services import assignments

base = Path(__file__).resolve().parents[2]
frames_dir = base / "test-images"
if not frames_dir.is_dir():
    frames_dir = base.parent / "test-images"
frames = sorted(frames_dir.glob("*.jpg"))
_job = None


def busy(sid=None, run=None):
    job = _job
    return bool(
        job
        and not job.task.done()
        and (sid is None or sid == job.sid)
        and (run is None or run == job.run)
    )


def prepare(sid, execution, route, action):
    if action == "start":
        if busy():
            raise HTTPException(
                409, "A hosted simulation is already running or finishing."
            )
        count = len(route["sampling_points"])
        if count > len(frames):
            raise HTTPException(
                400,
                f"Hosted simulator has {len(frames)} photos for {count} points. Increase spacing or sampling interval.",
            )
        if len(route.get("connectors", [])) != len(route["segments"]) - 1:
            raise HTTPException(400, "Regenerate the route to include connectors.")
    elif action != "stop" and not busy(sid, execution.get("run_id")):
        raise HTTPException(
            409, "Simulation interrupted. Stop this run, then start again."
        )


def dispatch(sid, execution, route, action):
    global _job
    if action == "start":
        _job = Simulation(sid, execution, route)
        _job.task = asyncio.create_task(_job.execute())
    elif busy(sid, execution["run_id"]):
        if action == "pause":
            _job.ready.clear()
        else:
            _job.stopped = action == "stop"
            _job.ready.set()


class Halt(Exception):
    pass


class Simulation:
    def __init__(self, sid, execution, route):
        self.sid = sid
        self.run = execution["run_id"]
        self.speed = execution["speed_mps"]
        self.route = route
        self.ready = asyncio.Event()
        self.ready.set()
        self.stopped = False
        self.position = route["segments"][0][0]
        self.heading = 0
        self.battery = 100
        self.last_sent = -100

    async def checkpoint(self):
        await self.ready.wait()
        if self.stopped:
            raise Halt

    def send(self, force=False):
        from app.routers.telemetry import update_boat_status

        if not force and monotonic() - self.last_sent < 4:
            return
        update_boat_status(
            BoatStatus(
                survey_id=self.sid,
                latitude=self.position["latitude"],
                longitude=self.position["longitude"],
                heading=self.heading,
                battery_percentage=self.battery,
                gps_status="simulated",
                sensor_status="simulated",
                camera_status="fixture",
                communication_status="connected",
            )
        )
        self.last_sent = monotonic()

    async def move(self, target):
        await self.checkpoint()
        a = self.position
        north = (target["latitude"] - a["latitude"]) * 110540
        east = (
            (target["longitude"] - a["longitude"])
            * 111320
            * math.cos(math.radians(a["latitude"]))
        )
        distance = math.hypot(north, east)
        if distance > 0:
            self.heading = math.degrees(math.atan2(east, north)) % 360
            duration = distance / self.speed
            n = max(1, math.ceil(duration))
            for i in range(1, n + 1):
                await self.checkpoint()
                await asyncio.sleep(duration / n)
                await self.checkpoint()
                self.position = {
                    k: a[k] + (target[k] - a[k]) * i / n
                    for k in ("latitude", "longitude")
                }
                self.battery = max(0, self.battery - 0.0001)
                self.send()
        self.position = target

    async def collect(self, point, photo):
        from app.routers.capture import submit

        await self.checkpoint()
        packet = dict(
            survey_id=self.sid,
            run_id=self.run,
            device_id="hosted",
            source="simulator",
            frame_source="fixture",
            planned_sample_point_id=point["sample_point_id"],
            latitude=point["latitude"],
            longitude=point["longitude"],
            heading=self.heading,
            timestamp=datetime.now(timezone.utc).isoformat(),
            ph=round(random.uniform(6.2, 8.5), 2),
            tds=round(random.uniform(100, 700), 2),
            turbidity=round(random.uniform(1, 40), 2),
            temperature=round(random.uniform(24, 34), 2),
        )
        frame = UploadFile(
            file=BytesIO(photo.read_bytes()),
            filename="frame.jpg",
            headers=Headers({"content-type": "image/jpeg"}),
        )
        try:
            await submit(json.dumps(packet), frame, hosted=True)
        finally:
            await frame.close()

    async def execute(self):
        from app.routers.boat import progress_run, complete_run, ProgressUpdate

        try:
            self.send(True)
            photos = iter(frames)
            for index, (start, end) in enumerate(self.route["segments"]):
                if index:
                    for step in self.route["connectors"][index - 1][1:]:
                        await self.move(step)
                await self.move(start)
                await progress_run(
                    self.sid,
                    ProgressUpdate(current_segment=index, current_waypoint=0),
                    self.run,
                )
                points = [
                    p
                    for p in self.route["sampling_points"]
                    if p["segment_index"] == index
                ]
                for point in sorted(points, key=lambda p: p["sample_index"]):
                    await self.move(point)
                    await self.collect(point, next(photos))
                await self.move(end)
                await progress_run(
                    self.sid,
                    ProgressUpdate(current_segment=index, current_waypoint=1),
                    self.run,
                )
            await self.checkpoint()
            self.send(True)
            await complete_run(self.sid, self.run)
        except Halt:
            return
        except Exception as exc:
            if self.stopped:
                return
            logging.error("Hosted simulation interrupted (%s)", type(exc).__name__)
            message = "Simulation interrupted. Check the archive, detector and service limits."
            if isinstance(exc, HTTPException) and isinstance(exc.detail, str):
                message = exc.detail[:240]
            # Never write over another run or a later stop.
            try:
                ref = db.collection("survey_execution").document(self.sid)
                survey = db.collection("surveys").document(self.sid)
                snap, doc = ref.get(), survey.get()
                state = snap.to_dict() or {}
                if state.get("run_id") == self.run and state.get("status") in (
                    "running",
                    "paused",
                ):
                    now = datetime.now(timezone.utc)
                    assignments.commit(
                        [
                            (
                                ref,
                                snap,
                                dict(
                                    status="stopped",
                                    updated_at=now,
                                    simulation_error=message,
                                ),
                            ),
                            (survey, doc, dict(status="cancelled", updated_at=now)),
                        ]
                    )
            except Exception:
                logging.error(
                    "Could not persist simulator interruption. Operator must stop run."
                )
