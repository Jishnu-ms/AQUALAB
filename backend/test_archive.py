"""No credentials or network required. Exercise live storage against a private bucket double."""

import io
import json
import os
from unittest import TestCase
from unittest.mock import patch

os.environ.update(
    DEMO="true", STATION_KEY="", GEMINI_API_KEY="", LLM_MODEL="", ROBOFLOW_API_KEY=""
)
from fastapi.testclient import TestClient
from PIL import Image
import httpx
from app.main import app
from app.core.config import settings
from app.core.firebase import db
from app.services import photos, previews


def picture(colour):
    data = io.BytesIO()
    Image.new("RGB", (56, 46), colour).save(data, format="PNG")
    return data.getvalue()


class Archive(TestCase):
    def setUp(self):
        self.api = TestClient(app)
        self.sid = self.api.post(
            "/api/surveys/",
            json=dict(
                name="Local test",
                mode="guided",
                boundary=[
                    dict(latitude=8 + 0.00004 * y, longitude=76 + 0.00004 * x)
                    for x, y in [(0, 0), (0, 1), (1, 1), (1, 0)]
                ],
            ),
        ).json()["survey_id"]
        self.surl = "/api/surveys/" + self.sid
        self.api.post(self.surl + "/route", json={}).raise_for_status()
        self.row = dict(
            survey_id=self.sid,
            device_id="01",
            source="hardware",
            frame_source="camera",
            planned_sample_point_id="S1-1",
            latitude=8,
            longitude=76,
            heading=90,
            ph=7,
            tds=160,
            temperature=26,
            turbidity=1,
            timestamp="2026-12-17T05:30:00Z",
        )
        self.raw = picture("green")
        self.images = {}
        self.public = False
        self.fail = False
        self.predictions = 0
        self.uploads = 0
        self.base = "https://mockproject.supabase.co/storage/v1/"
        self.bucket = "survey-images"
        self.key = "sb_secret_" + "offline-fixture"
        photos._checked = None
        for changed in [
            patch.multiple(
                settings,
                DEMO=False,
                SUPABASE_URL=self.base.split("/storage")[0],
                SUPABASE_BUCKET=self.bucket,
                SUPABASE_SERVICE_KEY=self.key,
            ),
            patch("httpx.AsyncClient.request", side_effect=self.mock),
        ]:
            changed.start()
            self.addCleanup(changed.stop)

    def mock(self, method, url, **kwargs):
        def res(code, data=None, raw=None):
            return httpx.Response(
                code, request=httpx.Request(method, url), json=data, content=raw
            )

        if url.endswith("/predict"):
            self.predictions += 1
            return res(
                200,
                dict(
                    success=True,
                    model="local",
                    image_width=56,
                    image_height=46,
                    detections=[],
                    detection_count=0,
                ),
            )
        self.assertTrue(url.startswith(self.base))
        self.assertEqual(kwargs["headers"]["apikey"], self.key)
        self.assertNotIn("Authorization", kwargs["headers"])
        path = url.removeprefix(self.base)
        if path == "bucket/" + self.bucket:
            return res(200, dict(name=self.bucket, public=self.public))
        if method == "POST":
            self.uploads += 1
            if self.fail:
                return res(503, {"private": self.key})
            self.assertTrue(
                path.startswith("object/" + self.bucket + "/" + self.sid + "/")
            )
            self.assertEqual(kwargs["headers"]["Content-Type"], "image/png")
            self.images[path] = kwargs["content"]
            return res(200, {"Key": path})
        self.assertTrue(path.startswith("object/authenticated/" + self.bucket + "/"))
        return res(200, raw=self.images[path.replace("authenticated/", "")])

    def post(self, action):
        return self.api.post(self.surl + "/commands", json={"command": action})

    def capture(self):
        return self.api.post(
            "/api/telemetry/capture",
            data={"reading": json.dumps(self.row)},
            files={"image": ("camera.png", self.raw, "image/png")},
        )

    def test_private_persistence_replay_restore_and_pdf_metadata(self):
        self.row["run_id"] = self.post("start").json()["execution"]["run_id"]
        r = self.capture()
        r.raise_for_status()
        sid = r.json()["sample_id"]
        rev = r.json()["detection_results"]["analysis_id"]
        self.assertTrue(self.capture().json()["replayed"])
        self.assertEqual((self.uploads, self.predictions), (1, 1))
        ref = db.collection("readings").document(sid)
        record = ref.get().to_dict()
        self.assertTrue(record["image_path"].startswith(f"{self.sid}/{sid}/"))
        self.assertNotIn(self.key, str(record))
        self.assertNotIn("PNG", str(record))
        self.assertIsNone(record["image_url"])
        previews.expire(self.sid, rev)
        photos._refs.clear()
        url = f"/api/detections/preview/{self.sid}/{sid}/"
        self.assertEqual(self.api.get(url + rev).content, self.raw)
        self.assertEqual(
            self.api.get(url.replace(self.sid, "OtherSurvey") + rev).status_code, 204
        )
        self.api.post("/api/boat/" + self.sid + "/complete").raise_for_status()
        new = picture("red")
        changed = self.api.post(
            "/api/detections/analyze/" + sid,
            files={"image": ("new.png", new, "image/png")},
        ).json()
        self.assertTrue(changed["has_original"])
        current = changed["detection_results"]["analysis_id"]
        self.assertEqual(self.api.get(url + rev).status_code, 204)
        self.assertEqual(
            self.api.get(url + current + "?original=true").content, self.raw
        )
        self.assertEqual(self.api.get(url + current).content, new)
        restored = self.api.post(
            "/api/detections/reanalyze/" + sid,
            json={"analysis_id": current, "mode": "local", "original": True},
        ).json()
        self.assertFalse(restored["has_original"])
        self.assertEqual(self.uploads, 2)
        report = self.api.post("/api/reports/" + self.sid, json={}).json()
        self.assertTrue(report["details"][0]["image_uploaded"])
        self.assertEqual(len(report["boundary"]), 4)
        self.assertNotIn(self.key, str(report))
        self.assertNotIn("image_path", str(report))
        self.assertEqual(
            self.api.get(url + report["details"][0]["analysis_id"]).content, self.raw
        )

    def test_private_bucket_required(self):
        self.public = True
        self.assertEqual(self.post("start").status_code, 503)
        self.assertEqual(self.uploads, 0)

    def test_failed_upload_is_retryable_without_false_point(self):
        self.row["run_id"] = self.post("start").json()["execution"]["run_id"]
        self.fail = True
        error = self.capture()
        self.assertEqual(error.status_code, 502)
        self.assertNotIn(self.key, error.text)
        self.assertFalse(
            self.api.get("/api/dashboard/" + self.sid).json()["map_samples"]
        )
        self.fail = False
        self.capture().raise_for_status()
        self.assertEqual(
            len(self.api.get("/api/dashboard/" + self.sid).json()["map_samples"]), 1
        )

    def test_cleanup_is_scoped_to_linked_keys(self):
        from delete_survey import keys, remove_objects
        from types import SimpleNamespace
        from fastapi import HTTPException
        import asyncio

        photo = self.sid + "/sample/" + "a" * 64 + ".jpg"
        other = self.sid + "/sample/" + "b" * 64 + ".png"
        record = {
            "survey_id": self.sid,
            "photo_versions": [photo, other],
            "image_path": photo,
        }
        item = SimpleNamespace(id="sample", to_dict=lambda: record)
        self.assertEqual(keys(self.sid, [item]), [photo, other])
        with patch("app.services.photos.call") as api:
            api.return_value = httpx.Response(
                200, json={"name": self.bucket, "public": False}
            )
            asyncio.run(remove_objects([photo, other]))
            self.assertEqual(api.call_args.args[0], "DELETE")
            self.assertEqual(
                json.loads(api.call_args.args[2])["prefixes"], [photo, other]
            )
        record["image_path"] = "wrong/sample/" + "a" * 64 + ".jpg"
        with self.assertRaises(HTTPException):
            keys(self.sid, [item])
