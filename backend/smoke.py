"""Run only against a temporary local demo server."""

import httpx, subprocess, sys
from pathlib import Path
import argparse
import os

parser = argparse.ArgumentParser()
parser.add_argument(
    "--photos",
    action="store_true",
    help="Use the bundled test photos with simulated readings",
)
args = parser.parse_args()
photos = Path(__file__).resolve().parents[1] / "test-images"
os.chdir(Path(__file__).resolve().parent)


c = httpx.Client(trust_env=False, base_url="http://127.0.0.1:8000")
if c.get("/health").json()["firebase"] != "demo":
    raise SystemExit("This check runs only with bash start.sh demo.")


def post(url, data):
    res = c.post("/api/" + url, json=data)
    res.raise_for_status()
    return res.json()


s = post(
    "surveys/",
    dict(
        name="Lake survey · Photo demo" if args.photos else "Lake • Integration test",
        mode="autonomous",
        boundary=[
            dict(latitude=8.524 + y * 0.00015, longitude=76.936 + x * 0.00015)
            for x, y in [(0, 0), (1, 0), (1, 1), (0, 1)]
        ],
    ),
)["survey_id"]
base = "surveys/" + s
route = post(base + "/route", {})
post(base + "/commands", dict(command="start"))
proc = subprocess.Popen(
    [
        sys.executable,
        "-m",
        "simulator.boat_simulator",
        "--survey-id",
        s,
        "--speed",
        "100",
        *(["--frames", str(photos)] if args.photos else []),
    ]
)
import time

try:
    for i in range(35):
        time.sleep(1)
        if c.get("/api/" + base + "/execution").json()["status"] == "completed":
            break
    else:
        raise RuntimeError("Simulator failed")
finally:
    proc.terminate()
    proc.wait()
r = post("reports/" + s, {})
assert r["images"] == r["samples"] == r["matched_ids"] == route["total_sampling_points"]
print(
    "Survey ID",
    s,
    "· Samples",
    r["samples"],
    "· Outside bands",
    r["combined"],
    "% · Detections",
    r["detections"],
)
print("Open http://localhost:5174, refresh the survey list, then select Vision.")
