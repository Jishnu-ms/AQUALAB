import os, io, json
from pathlib import Path
from PIL import Image, ImageDraw

import time
import math
import random
import argparse

from datetime import datetime, timezone

import httpx


class AssignmentEnded(Exception):
    """The station cancelled the active simulator run."""


class BoatSimulator:
    def __init__(self, base_url, survey_id, speed=2.0):
        self.base_url = base_url.rstrip("/")
        self.survey_id = survey_id
        self.speed = max(0.1, speed)

        self.client = httpx.Client(
            trust_env=False, timeout=120 if base_url.startswith("https://") else 30
        )
        self.automatic = survey_id is None
        self.device_id = "sim-01" if self.automatic else "simulation"
        self.device_path = "/api/devices/sim-01"
        if self.automatic:
            from getpass import getpass

            key = os.getenv("DEVICE_KEY") or getpass("sim-01 device key: ").strip()
            if not key:
                raise ValueError("Provide the sim-01 device key")
            self.client.headers["X-Device-Key"] = key
        elif os.getenv("STATION_KEY"):
            self.client.headers["X-Station-Key"] = os.environ["STATION_KEY"]

        self.frames = []
        self.route = {}
        self.segments = []
        self.connectors = []
        self.sampling_points = []

        self.running = False
        self.paused = False

        self.latitude = None
        self.longitude = None
        self.heading = 0.0
        self.battery = 100.0

    def request(self, method, path, **kwargs):
        response = self.client.request(
            method,
            f"{self.base_url}{path}",
            **kwargs,
        )
        # A pause or stop can arrive while a packet is being processed.
        # Keep the exact original upload for retry when the run resumes.
        if (
            response.status_code == 409
            and self.automatic
            and self.running
            and path.rsplit("/", 1)[-1]
            in {"progress", "capture", "complete", "status", "route"}
        ):
            self._last_check = -100
            self.handle_commands()
            if not self.running:
                raise AssignmentEnded
            if self.paused and not getattr(self, "_waiting", False):
                self._waiting = True
                try:
                    if not self.wait_if_paused():
                        raise AssignmentEnded
                finally:
                    self._waiting = False
                response = self.client.request(
                    method, f"{self.base_url}{path}", **kwargs
                )
        response.raise_for_status()

        if response.content:
            return response.json()

        return {}

    def endpoint(self, action):
        if self.automatic:
            return f"{self.device_path}/{action}"
        if action in ("capture", "status"):
            return f"/api/telemetry/{action}"
        return f"/api/boat/{self.survey_id}/{action}"

    def get_route(self):
        result = self.request(
            "GET",
            self.endpoint("route"),
        )

        self.route = result
        self.segments = result.get("segments", [])
        self.connectors = result.get("connectors", [])
        self.sampling_points = result.get("sampling_points", [])

        if not self.segments:
            raise RuntimeError("Survey route contains no transects")

        if len(self.connectors) != len(self.segments) - 1:
            raise RuntimeError(
                "Route is missing safe connectors. Regenerate the route."
            )

        if not self.sampling_points:
            raise RuntimeError("Route contains no sampling points")

        self.point_index = {
            pt["sample_point_id"]: i for i, pt in enumerate(self.sampling_points)
        }
        print(f"Loaded {len(self.segments)} survey transects")
        print(f"Loaded {len(self.connectors)} safe connectors")
        print(f"Loaded {len(self.sampling_points)} sampling locations")

    def acknowledge(self, command_id, status):
        self.request(
            "PATCH",
            f"/api/boat/commands/{command_id}/ack",
            json={"status": status},
        )

    def send_status(self):
        now = time.monotonic()
        if now - getattr(self, "_last_packet", -100) < 4:
            return
        self._last_packet = now
        if self.latitude is None:
            return

        self.request(
            "POST",
            self.endpoint("status"),
            json={
                "survey_id": self.survey_id,
                "latitude": self.latitude,
                "longitude": self.longitude,
                "heading": self.heading,
                "battery_percentage": self.battery,
                "gps_status": "active",
                "sensor_status": "simulated",
                "camera_status": "simulated",
                "communication_status": "connected",
            },
        )

    def send_reading(self, planned_point):
        index = self.point_index[planned_point["sample_point_id"]]
        if self.frames:
            with Image.open(self.frames[index]) as img:
                frame = img.convert("RGB")
        else:
            # Test patterns exercise real inference without claiming camera coverage.
            frame = Image.new("RGB", (640, 480), (25, 80, 106))
            draw = ImageDraw.Draw(frame)
            draw.text((25, 25), f"SYNTHETIC TEST FRAME {index + 1}", fill="white")
            for y in range(60, 480, 18):
                draw.line(
                    [(x, y + 4 * math.sin(x / 30 + index)) for x in range(640)],
                    fill=(47, 125, 145),
                )
        buf = io.BytesIO()
        frame.save(buf, format="JPEG", quality=90)
        packet = {
            "device_id": self.device_id,
            "run_id": self.run_id,
            "frame_source": "fixture" if self.frames else "synthetic",
            "survey_id": self.survey_id,
            "planned_sample_point_id": planned_point["sample_point_id"],
            "source": "simulator",
            "latitude": self.latitude,
            "longitude": self.longitude,
            "heading": self.heading,
            "ph": round(random.uniform(6.2, 8.5), 2),
            "tds": round(random.uniform(100, 700), 2),
            "turbidity": round(random.uniform(1, 40), 2),
            "temperature": round(random.uniform(24, 34), 2),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        for attempt in range(3):
            try:
                result = self.request(
                    "POST",
                    self.endpoint("capture"),
                    timeout=100,
                    data={"reading": json.dumps(packet)},
                    files={"image": ("frame.jpg", buf.getvalue(), "image/jpeg")},
                )
                print(
                    "YOLO:",
                    result["detection_results"]["detection_count"],
                    "detections",
                )
                break
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                code = getattr(getattr(exc, "response", None), "status_code", 503)
                if code < 500 or attempt == 2:
                    raise
                time.sleep(2**attempt)
        sample_id = result.get("sample_id")

        print(
            f"Sample {planned_point['sample_point_id']} recorded | "
            f"ID={sample_id} | "
            f"GPS=({self.latitude:.6f}, {self.longitude:.6f})"
        )

        return sample_id

    def update_progress(self, segment, waypoint):
        self.request(
            "POST",
            self.endpoint("progress"),
            json={
                "current_segment": segment,
                "current_waypoint": waypoint,
            },
        )

    def handle_commands(self):
        now = time.monotonic()
        if now - getattr(self, "_last_check", -100) < 2:
            return
        self._last_check = now
        if self.automatic:
            self.check_assignment()
            return
        result = self.request(
            "GET",
            f"/api/boat/{self.survey_id}/commands/pending",
        )

        for command in result.get("commands", []):
            command_id = command["command_id"]
            action = command["command"]

            try:
                if action == "start":
                    self.run_id = command["run_id"]
                    self.get_route()
                    if self.frames and len(self.frames) < len(self.sampling_points):
                        raise RuntimeError(
                            "Provide a distinct fixture file for each planned point"
                        )

                    first = self.segments[0][0]
                    self.latitude = first["latitude"]
                    self.longitude = first["longitude"]

                    self.running = True
                    self.paused = False

                    print("Survey started")

                elif action == "pause":
                    self.paused = True
                    print("Survey paused")

                elif action == "resume":
                    self.paused = False
                    print("Survey resumed")

                elif action == "stop":
                    self.running = False
                    self.paused = False
                    print("Survey stopped")

                self.acknowledge(command_id, "received")

            except Exception:
                self.acknowledge(command_id, "failed")
                raise

    def check_assignment(self):
        # Heartbeat also returns the latest command, so each poll is one HTTP call.
        state = self.request(
            "POST",
            self.device_path + "/heartbeat",
            json={"battery_percentage": self.battery, "gps_status": "simulated"},
        )
        status, run = state["status"], state["run_id"]
        if status == "idle":
            self.running = self.paused = False
            self.survey_id = None
            return
        if status == "expired":
            raise RuntimeError("Start expired. Stop the run in Mission control.")
        if status == "stopping":
            self.running = self.paused = False
        elif self.running and run != self.run_id:
            raise RuntimeError("Assignment changed. Restart the simulator.")
        elif not self.running and status != "assigned":
            # Never replay previous points after a client restart.
            print("Unfinished run. Stop it in Mission control before restarting.")
            return
        if state["acknowledged"]:
            return
        result = self.request(
            "POST",
            self.device_path + "/accept",
            json={"run_id": run, "command_id": state["command_id"]},
        )
        if status == "stopping":
            self.survey_id = None
            print("Stopped. Waiting for another assignment.")
            return
        if status == "assigned":
            self.survey_id = state["survey_id"]
            self.run_id = run
            self.client.headers["X-Run-Id"] = run
            print(f"Assigned survey {self.survey_id}")
            self.get_route()
            if self.frames and len(self.frames) < len(self.sampling_points):
                raise RuntimeError(
                    "Not enough images. Stop this run and supply one per point."
                )
            first = self.segments[0][0]
            self.latitude = first["latitude"]
            self.longitude = first["longitude"]
            self.running = True
        self.paused = result["status"] == "paused"
        print("Device confirmed", state["command"])

    @staticmethod
    def distance_m(a, b):
        lat1 = math.radians(a["latitude"])
        lat2 = math.radians(b["latitude"])
        dlat = lat2 - lat1
        dlon = math.radians(b["longitude"] - a["longitude"])

        value = (
            math.sin(dlat / 2) ** 2
            + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        )

        return 6371000 * 2 * math.asin(math.sqrt(value))

    @staticmethod
    def bearing(a, b):
        lat1 = math.radians(a["latitude"])
        lat2 = math.radians(b["latitude"])
        dlon = math.radians(b["longitude"] - a["longitude"])

        y = math.sin(dlon) * math.cos(lat2)
        x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(
            lat2
        ) * math.cos(dlon)

        return (math.degrees(math.atan2(y, x)) + 360) % 360

    def wait_if_paused(self):
        while self.running and self.paused:
            self.handle_commands()
            self.send_status()
            time.sleep(1)

        return self.running

    def move_to(self, target):
        current = {
            "latitude": self.latitude,
            "longitude": self.longitude,
        }

        distance = self.distance_m(current, target)

        if distance < 0.15:
            self.latitude = target["latitude"]
            self.longitude = target["longitude"]
            return self.running

        steps = max(1, math.ceil(distance / self.speed))
        self.heading = self.bearing(current, target)

        for step in range(1, steps + 1):
            self.handle_commands()

            if not self.running:
                return False

            if not self.wait_if_paused():
                return False

            fraction = step / steps

            self.latitude = (
                current["latitude"]
                + (target["latitude"] - current["latitude"]) * fraction
            )

            self.longitude = (
                current["longitude"]
                + (target["longitude"] - current["longitude"]) * fraction
            )

            self.battery = max(0, self.battery - 0.0001)

            self.send_status()
            time.sleep(1)

        return self.running

    def execute_survey(self):
        points_by_segment = {}

        for point in self.sampling_points:
            points_by_segment.setdefault(point["segment_index"], []).append(point)

        for segment_index, segment in enumerate(self.segments):
            if not self.running:
                return False

            if not self.wait_if_paused():
                return False

            # Follow the safe connector from the previous transect.
            if segment_index > 0:
                connector = self.connectors[segment_index - 1]

                print(f"Following connector to transect {segment_index + 1}")

                for waypoint in connector[1:]:
                    if not self.move_to(waypoint):
                        return False

            start, end = segment

            if not self.move_to(start):
                return False

            self.update_progress(segment_index, 0)

            # Visit every planned sampling location in order.
            planned_points = sorted(
                points_by_segment.get(segment_index, []),
                key=lambda p: p["sample_index"],
            )

            for point in planned_points:
                if not self.wait_if_paused():
                    return False

                if not self.move_to(point):
                    return False

                # Simulated measurement collection at this location.
                self.send_reading(point)

            # Finish the transect.
            if not self.move_to(end):
                return False

            self.update_progress(segment_index, 1)

            print(f"Completed transect {segment_index + 1}")

        return True

    def run_survey(self):
        try:
            while True:
                try:
                    return self.listen()
                except AssignmentEnded:
                    print("Run cancelled. Waiting for a new assignment.")
        finally:
            self.client.close()

    def listen(self):
        print("Starting boat simulator")
        print(f"Backend: {self.base_url}")
        print(
            "Automatic assignment · sim-01"
            if self.automatic
            else f"Survey: {self.survey_id}"
        )
        print("Waiting for dashboard Start Survey command...")

        while True:
            self.handle_commands()

            if self.running and not self.paused:
                completed = self.execute_survey()

                if completed and self.running:
                    self._last_packet = -100
                    self.send_status()
                    self.request(
                        "POST",
                        self.endpoint("complete"),
                    )

                    print("All transects completed")
                    print(f"Total planned measurements: {len(self.sampling_points)}")

                self.running = False
                self.paused = False

            time.sleep(1 if self.running else 5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--survey-id")
    source.add_argument(
        "--auto", action="store_true", help="Listen for sim-01 assignments"
    )
    parser.add_argument(
        "--backend",
        default="http://127.0.0.1:8000",
    )
    parser.add_argument(
        "--speed",
        type=float,
        default=2.0,
        help="Simulated movement speed in metres per second",
    )

    parser.add_argument(
        "--frames", type=Path, help="Sorted frame files, one per planned point"
    )
    args = parser.parse_args()
    from dotenv import dotenv_values
    from urllib.parse import urlparse

    target = urlparse(args.backend)
    if (
        args.auto
        and target.scheme != "https"
        and target.hostname not in ("127.0.0.1", "localhost")
    ):
        parser.error("Use HTTPS for a remote device")

    # Resolve private settings only for the local API.
    check = httpx.get(
        args.backend.rstrip("/") + "/health", trust_env=False, timeout=120
    ).json()
    if (
        check.get("firebase") != "demo"
        and args.backend.rstrip("/") == "http://127.0.0.1:8000"
    ):
        os.environ.setdefault(
            "STATION_KEY",
            dotenv_values(Path.home() / ".config/aqualab/station.env").get(
                "STATION_KEY"
            )
            or "",
        )

    simulator = BoatSimulator(
        args.backend,
        args.survey_id,
        args.speed,
    )

    if args.frames:
        simulator.frames = sorted(
            p
            for p in args.frames.iterdir()
            if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        )
        if not simulator.frames:
            parser.error("Frame directory is empty")
    try:
        simulator.run_survey()
    except KeyboardInterrupt:
        print("\nSimulator interrupted")
    except Exception as error:
        print(f"Simulator error: {error}")
        if isinstance(error, httpx.HTTPStatusError):
            print(error.response.text[:300])
        raise SystemExit(1)
