import os

os.environ["DEMO"] = "true"
os.environ["STATION_KEY"] = ""
os.environ["LLM_MODEL"] = ""
os.environ["GEMINI_API_KEY"] = ""
from unittest import TestCase
from unittest.mock import patch, Mock
from app.main import app
from app.core.config import settings
from app.core.firebase import encode, decode
from fastapi.testclient import TestClient


class Integration(TestCase):
    def test_lifecycle(self):
        c = TestClient(app)
        s = c.post(
            "/api/surveys/",
            json=dict(
                name="Field",
                mode="guided",
                boundary=[
                    dict(latitude=8 + y * 0.0002, longitude=76 + x * 0.0002)
                    for x, y in [(0, 0), (1, 0), (1, 1), (0, 1)]
                ],
            ),
        ).json()["survey_id"]
        base = "/api/surveys/" + s
        route = c.post(base + "/route", json={}).json()["route"]
        self.assertEqual(decode(encode(route)), route)
        self.assertEqual(c.get(base + "/route").json()["segments"], route["segments"])
        for action in ["start", "pause", "resume", "stop"]:
            self.assertEqual(
                c.post(base + "/commands", json={"command": action}).status_code, 200
            )
        packet = dict(
            survey_id=s,
            device_id="a",
            event_id="1",
            heading=0,
            latitude=8,
            longitude=76,
            ph=7,
            tds=550,
            turbidity=2,
            temperature=28,
            timestamp="2026-12-01T00:00:00Z",
        )
        url = "/api/telemetry/readings"
        sample = c.post(url, json=packet).json()["sample_id"]
        self.assertEqual(c.post(url, json=packet).json()["sample_id"], sample)
        self.assertEqual(c.post(url, json=dict(packet, ph=8)).status_code, 409)
        with (
            patch.object(settings, "LLM_MODEL", "mock"),
            patch("app.routers.reports.httpx.post") as post,
        ):
            post.return_value.json.return_value = {
                "choices": [{"message": {"content": "Test interpretation"}}]
            }
            report = c.post("/api/reports/" + s).json()
            self.assertEqual(report["combined"], 25)
            self.assertEqual(report["samples"], 1)
            self.assertEqual(report["narrative"], "Test interpretation")
            self.assertNotIn(sample, str(post.call_args))
        with patch("app.services.vision.httpx.AsyncClient.post") as infer:
            infer.return_value = Mock()
            infer.return_value.json.return_value = {
                "success": True,
                "detection_count": 1,
                "detections": [{"box": [[1, 2], [3, 4]]}],
            }
            self.assertEqual(
                c.post(
                    "/api/detections/analyze/" + sample,
                    files={"image": ("sample.jpg", b"mock", "image/jpeg")},
                ).status_code,
                200,
            )
            self.assertEqual(
                c.get("/api/dashboard/" + s).json()["summary"]["total_detections"], 1
            )
