import os

os.environ.update(DEMO="true", STATION_KEY="", GEMINI_API_KEY="", LLM_MODEL="")
from unittest import TestCase
from unittest.mock import patch, Mock
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.core.firebase import db
from app.routers.reports import calculate, narrative
import json


class PairTests(TestCase):
    def setUp(self):
        self.c = TestClient(app)
        self.s = self.c.post(
            "/api/surveys/",
            json=dict(
                name="test",
                mode="autonomous",
                boundary=[
                    dict(latitude=8 + y * 0.00004, longitude=76 + x * 0.00004)
                    for x, y in [(0, 0), (1, 0), (1, 1), (0, 1)]
                ],
            ),
        ).json()["survey_id"]
        b = "/api/surveys/" + self.s
        self.c.post(b + "/route", json={}).raise_for_status()
        run = self.c.post(b + "/commands", json={"command": "start"}).json()[
            "execution"
        ]["run_id"]
        self.p = dict(
            survey_id=self.s,
            run_id=run,
            planned_sample_point_id="S1-1",
            source="hardware",
            device_id="boat1",
            frame_source="camera",
            latitude=8.00002,
            longitude=76.00002,
            heading=0,
            ph=7,
            temperature=25,
            tds=150,
            turbidity=7,
            timestamp="2026-12-15T08:15:00Z",
        )

    def send(self, p):
        return self.c.post(
            "/api/telemetry/capture",
            data={"reading": json.dumps(p)},
            files={"image": ("x.jpg", b"image_content_never_store", "image/jpeg")},
        )

    def test_pair(self):
        end = "/api/boat/" + self.s + "/complete"
        self.assertEqual(self.c.post(end).status_code, 409)
        self.assertEqual(self.send(dict(self.p, ph=-1)).status_code, 422)
        self.assertEqual(self.send(dict(self.p, run_id="0" * 32)).status_code, 409)
        with patch("app.services.vision.httpx.AsyncClient.post") as call:
            call.return_value = Mock()
            call.return_value.json.return_value = {"success": False}
            self.assertEqual(self.send(self.p).status_code, 502)
            self.assertEqual(self.c.post(end).status_code, 409)
            call.return_value.json.return_value = {
                "success": True,
                "detection_count": 1,
                "detections": [
                    {
                        "class_id": 1,
                        "label": "biodegradable waste",
                        "confidence": 0.88,
                        "xyxy": [1, 2, 3, 4],
                    }
                ],
            }
            sid = self.send(self.p).json()["sample_id"]
            self.assertTrue(self.send(self.p).json()["replayed"])
            self.assertEqual(self.send(dict(self.p, ph=8)).status_code, 409)
            self.assertEqual(call.call_count, 2)
        saved = db.collection("readings").document(sid).get().to_dict()
        self.assertNotIn("image_content_never_store", str(saved))
        self.assertEqual(self.c.post(end).status_code, 200)
        self.assertTrue(self.send(self.p).json()["replayed"])
        report = self.c.post(
            "/api/reports/" + self.s,
            json={"debris_kg": 48, "crew": 3, "kg_per_person_hour": 4},
        ).json()
        self.assertIn("4.00 hours", report["workload"])
        self.assertEqual(report["classes"]["biodegradable waste"], 1)

    def test_gemini(self):
        row = dict(self.p, sample_id="fake-private-id")
        summary = calculate([row], {})
        with (
            patch.object(settings, "GEMINI_API_KEY", "dummy"),
            patch("app.routers.reports.httpx.post") as send,
        ):
            send.return_value.json.return_value = {
                "candidates": [{"content": {"parts": [{"text": "lab interpretation"}]}}]
            }
            self.assertEqual(narrative(summary, [row])[1], "lab interpretation")
            self.assertIn("generateContent", send.call_args.args[0])
            data = json.loads(
                send.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
            )
            self.assertEqual(data["values"], [[7, 150, 7, 25]])
            for private in ["latitude", "longitude", "fake-private-id", self.s]:
                self.assertNotIn(private, str(data))
