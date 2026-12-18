import io
import json
import os
import unittest
from unittest.mock import patch

os.environ.update(
    DEMO="true", STATION_KEY="", GEMINI_API_KEY="", LLM_MODEL="", ROBOFLOW_API_KEY=""
)
from PIL import Image
import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.core.firebase import db
from app.services import previews
from app.services.vision import category, normalize


def response(data, code=200):
    return httpx.Response(
        code, json=data, request=httpx.Request("POST", "https://example.invalid")
    )


def prediction(x=12):
    return {
        "x": x,
        "y": 10,
        "width": 10,
        "height": 8,
        "class": "bottle",
        "class_id": 0,
        "confidence": 0.7,
    }


class VisionTest(unittest.TestCase):
    def setUp(self):
        self.c = TestClient(app)
        self.sid = self.c.post(
            "/api/surveys/",
            json={
                "name": "Bench",
                "mode": "guided",
                "boundary": [
                    {"latitude": 8 + dy * 0.00004, "longitude": 76 + dx * 0.00004}
                    for dx, dy in [(0, 0), (1, 0), (1, 1), (0, 1)]
                ],
            },
        ).json()["survey_id"]
        self.base = "/api/surveys/" + self.sid
        self.c.post(self.base + "/route", json={}).raise_for_status()
        im = Image.new("RGB", (40, 30))
        buf = io.BytesIO()
        exif = im.getexif()
        exif[270] = "private camera description"
        im.save(buf, "JPEG", exif=exif)
        self.data = buf.getvalue()
        self.files = {"image": ("img.jpg", self.data, "image/jpeg")}
        self.row = dict(
            survey_id=self.sid,
            device_id="boat-01",
            planned_sample_point_id="S1-1",
            frame_source="camera",
            source="hardware",
            latitude=8.00,
            longitude=76,
            heading=90,
            ph=7,
            tds=400,
            temperature=27,
            turbidity=4,
            timestamp="2026-12-16T06:00:00Z",
        )
        self.key = patch.object(settings, "ROBOFLOW_API_KEY", "private-test-key")
        self.key.start()
        self.addCleanup(self.key.stop)

    def sample(self):
        return self.c.post("/api/telemetry/readings", json=self.row).json()["sample_id"]

    def fake(self, url, **kw):
        if "serverless.roboflow.com" in url:
            import base64

            self.assertEqual(kw["headers"]["Authorization"], "Bearer private-test-key")
            self.assertTrue(kw["json"]["disable_sinks"])
            self.assertNotIn(self.sid, str(kw["json"]))
            self.assertNotIn(
                b"private camera",
                base64.b64decode(kw["json"]["inputs"]["image"]["value"]),
            )
            return response(
                {
                    "outputs": [
                        {
                            "predictions": {
                                "predictions": [prediction(), prediction(28)]
                            },
                            "visualization": {
                                "type": "base64",
                                "value": "never-persist-this",
                            },
                        }
                    ]
                }
            )
        return response(
            {
                "success": True,
                "detections": [
                    {
                        "class_name": "plastic bottle",
                        "class_id": 5,
                        "bbox": {"x1": 7, "y1": 6, "x2": 17, "y2": 14},
                        "confidence": 0.93,
                    }
                ],
                "detection_count": 1,
                "model": "local9",
                "image_width": 40,
                "image_height": 30,
                "annotated_image_base64": "never-persist-this",
            }
        )

    def test_survey_compare_and_selection(self):
        self.c.post(
            self.base + "/detector", json={"mode": "compare"}
        ).raise_for_status()
        execution = self.c.post(
            self.base + "/commands", json={"command": "start"}
        ).json()["execution"]
        self.assertEqual(execution["detection_mode"], "compare")
        self.assertEqual(
            self.c.post(self.base + "/detector", json={"mode": "cloud"}).status_code,
            409,
        )

        def capture():
            return self.c.post(
                "/api/telemetry/capture",
                data={
                    "reading": json.dumps(dict(self.row, run_id=execution["run_id"]))
                },
                files=self.files,
            )

        with patch("httpx.AsyncClient.post", side_effect=self.fake) as calls:
            first = capture()
            first.raise_for_status()
            self.assertTrue(capture().json()["replayed"])
            self.assertEqual(calls.call_count, 2)
        sample = first.json()["sample_id"]
        d = first.json()["detection_results"]
        self.assertEqual(d["provider"], "local")
        self.assertEqual(d["alternate"]["detections"][0]["xyxy"], [7, 6, 17, 14])
        self.assertEqual(d["alternate"]["detections"][0]["waste_category"], "review")
        self.assertEqual(d["detections"][0]["waste_category"], "non-biodegradable")
        self.c.post("/api/boat/" + self.sid + "/complete").raise_for_status()

        def report():
            return self.c.post("/api/reports/" + self.sid, json={}).json()

        self.assertEqual(report()["detections"], 1)
        selection = "/api/detections/" + sample + "/selection"
        self.assertEqual(
            self.c.post(
                selection, json={"analysis_id": "stale", "provider": "cloud"}
            ).status_code,
            409,
        )
        self.c.post(
            selection, json={"analysis_id": d["analysis_id"], "provider": "cloud"}
        ).raise_for_status()
        r = report()
        self.assertEqual(r["detections"], 2)
        self.assertEqual(r["details"][0]["alternate_count"], 1)
        self.assertEqual(r["classes"], {"bottle": 2})
        stored = db.collection("readings").document(sample).get().to_dict()
        for token in [
            "never-persist-this",
            "base64",
            "private-test-key",
            "private camera",
        ]:
            self.assertNotIn(token, str(stored))
        self.assertIsNone(stored["image_url"])
        self.assertEqual(
            self.c.get("/api/dashboard/" + self.sid).json()["summary"][
                "total_detections"
            ],
            2,
        )

    def test_cloud_preview_survives_cache_expiry_and_no_stale_frame(self):
        sample = self.sample()
        url = "/api/detections/analyze/" + sample
        with patch("httpx.AsyncClient.post", side_effect=self.fake):

            def send():
                d = self.c.post(url, data={"mode": "cloud"}, files=self.files).json()[
                    "detection_results"
                ]
                return d["analysis_id"]

            rev = send()
            preview = "/api/detections/preview/" + self.sid + "/" + sample + "/"
            frame = self.c.get(preview + rev)
            self.assertIn("no-store", frame.headers["cache-control"])
            self.assertEqual(frame.content, self.data)
            other = send()
            self.assertEqual(self.c.get(preview + rev).status_code, 204)
            with patch.object(settings, "STATION_KEY", "test"):
                self.assertEqual(self.c.get(preview + other).status_code, 401)
            previews.expire(self.sid, other)
            self.assertEqual(self.c.get(preview + other).content, self.data)

    def test_invalid_cloud_response_does_not_replace_result(self):
        s = self.sample()
        url = "/api/detections/analyze/" + s
        with patch("httpx.AsyncClient.post", side_effect=self.fake):
            r = self.c.post(url, files=self.files).json()["detection_results"]
        with patch(
            "httpx.AsyncClient.post",
            return_value=response({"outputs": [{"image": "bad"}]}),
        ):
            self.assertEqual(
                self.c.post(url, files=self.files, data={"mode": "cloud"}).status_code,
                502,
            )
        with patch("httpx.AsyncClient.post", return_value=response({}, 429)):
            self.assertEqual(
                self.c.post(url, files=self.files, data={"mode": "cloud"}).status_code,
                429,
            )
        with patch.object(settings, "ROBOFLOW_API_KEY", ""):
            self.assertEqual(
                self.c.post(url, files=self.files, data={"mode": "cloud"}).status_code,
                409,
            )
        self.assertEqual(
            self.c.get("/api/detections/" + s).json()["detection_results"], r
        )

    def test_categories(self):
        self.assertEqual(category("carton"), "review")
        self.assertEqual(category("Plastic packaging"), "non-biodegradable")
        self.assertEqual(category("paper"), "biodegradable")
        self.assertEqual(
            normalize({"detections": [], "detection_count": 0}, "local")[
                "detection_count"
            ],
            0,
        )
