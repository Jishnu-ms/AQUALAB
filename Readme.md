AquaLab | Run the water monitoring station

AquaLab runs a React dashboard, a FastAPI backend and a CPU-based YOLO11 floating waste detector on one laptop. Each planned point pairs pH, total dissolved solids (TDS), turbidity and temperature with one surface photo.

**First run for the hardware manufacturer:** Follow sections 1–2. You can complete a four-point survey and export a PDF without a boat, Firebase account or Gemini key.

| Goal | Where to start |
| --- | --- |
| Verify the software with a four-point test | Sections 1–2 |
| Draw a route and test your own photos | Sections 3–4 |
| Save a report or CSV | Section 5 |
| Use Firestore and Gemini | Section 6 |
| Connect the physical boat | Section 7 |
| Restart or troubleshoot | Sections 8–9 |

## 1. Install once on Linux Mint

Use Python 3.12 with `venv`, Node.js 22 or 24, npm, Bash and an internet connection. The detector model is bundled. No GPU is required. Online map tiles need internet access.

Extract the ZIP into a writable folder. If an external drive blocks execution, extract into your home directory instead. Open **two terminals in the same AquaLab directory**. This is the folder containing `install.sh`, `start.sh` and `simulate.sh`. Run all commands from there.

**Terminal 1** — check the tools and install dependencies.

```bash
python3 --version
node --version
npm --version
ls install.sh start.sh simulate.sh
bash install.sh
```

The installer creates `backend/.venv`, installs Python packages, runs `npm ci` and builds the dashboard. Wait for `Ready`. The scripts use the virtual environment directly.

## 2. Start the station and verify four points

**Terminal 1** — start all three services and leave this terminal open.

```bash
bash start.sh demo
```

Wait for both API startup messages. Open the dashboard and check these links on the same laptop.

| Service | Local address | Expected result |
| --- | --- | --- |
| Dashboard | [localhost:5174](http://localhost:5174) | Station opens. An empty survey list is normal. |
| Backend | [127.0.0.1:8000/health](http://127.0.0.1:8000/health) | `status` is `healthy` and `firebase` is `demo`. |
| YOLO11 | [127.0.0.1:8001/health](http://127.0.0.1:8001/health) | `ready` is `true` and both waste classes appear. |
| API explorer | [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) | FastAPI endpoints and request schemas open. |

**Terminal 2** — run this automatic test only in demo mode.

```bash
(cd backend && .venv/bin/python smoke.py)
```

The test creates a survey, starts its own simulator, submits four synthetic images and four sets of simulated sensor readings, runs the real detector and requests a calculated report. You do not need to press Start for this test.

**Pass check:** Click **Reload surveys** beside the survey selector. Choose **Lake • Integration test**. Station should show **completed** and **4 / 4 paired points**. Open **Samples** to inspect the rows. Zero detected objects is a valid result. Go to section 5 to export a PDF.

> Demo records are held in memory and disappear when you stop the backend. Save any exports before restarting. Demo mode leaves Firestore and Gemini unused.

## 3. Plan your own survey

Keep terminal 1 running. In the dashboard:

1. Select **New survey**, enter a name and choose **autonomous** or **guided**. On the real boat, firmware steers in autonomous mode and an operator steers in guided mode.
2. Click three or more corners around a water area without crossing the boundary lines. Select **Create survey**.
3. In **Station → Route planner**, review the settings below and click **Generate route**.
4. Check the planned point count in **Mission control**. Copy the **full survey ID** beside the survey name. The dropdown shows only its last five characters.

| Setting | Default | Effect |
| --- | ---: | --- |
| Transect spacing | 10 m | Larger values usually produce fewer survey lines. |
| Sampling interval | 10 m | Larger values produce fewer stops along each line. |
| Boundary margin | 0.5 m | Moves the route inward. Check actual clearance before field use. |

Sampling stops lie inside the survey lines. The two endpoints of a line track navigation progress. Each planned stop needs its own paired capture.

## 4. Run one simulator for your survey

**Terminal 2** — enter the full ID when prompted. Choose **one** of the next two launch options.

```bash
read -r -p "Paste the full survey ID: " SURVEY_ID
```

### Option A · Simulated readings and test patterns

```bash
bash simulate.sh --survey-id "$SURVEY_ID" --speed 2
```

### Option B · Simulated readings and your own photos

Create a folder in the project root.

```bash
mkdir -p frames
```

Copy one distinct JPEG, PNG or WebP photo per planned point into `AquaLab/frames/`. Use names such as `0001.jpg`, `0002.jpg`, `0003.jpg` in route order. The simulator sorts filenames alphabetically. For a four-point route supply at least four files. Use images within 12 megapixels and keep each upload within 8 MiB.

```bash
bash simulate.sh --survey-id "$SURVEY_ID" --speed 2 --frames "$PWD/frames"
```

The absolute path matters because the launcher changes into `backend/`. Speed is in metres per second. The simulator still generates the water readings when you use real photos.

### Start and monitor either option

Wait for the simulator to say it is waiting for a command. Click **Start** under **Station → Mission control**. Check the latest boat packet, mapped positions and paired count. Use **Pause**, **Resume** or **Stop** as needed. Commands are queued, so verify the controller response.

After completion, press **Ctrl+C** in terminal 2 to stop idle polling. For a different survey, run the ID prompt and launch command again.

**To test a single photo:** Open **Vision**, select an existing test sample, choose a file and click **Analyze image**. This replaces the previous analysis for that sample. Use a disposable test survey. The dashboard draws detection boxes without the original photo. Firebase stores the readings and detection results only.

## 5. Review and export

- **Station** shows the current run. Select the debris intensity layer to inspect locations with detections.
- **Samples** contains sensor history and CSV export. Use **Refresh history** after reconnecting.
- **Vision** shows predicted biodegradable and non-biodegradable waste, confidence and boxes.
- **Reports** generates the survey report. Leave all cleanup inputs blank or enter estimated debris mass in kg, crew size and kg collected per person-hour. Click **Generate report**, then **Download PDF** before switching surveys.

Reports combine **all saved runs for the selected survey**. Use separate survey IDs for simulations and fieldwork. The combined percentage is the share of sensor checks outside the project's example bands. It cannot establish pollution concentration or water safety. Collection time depends on the entered workload assumptions. See [Sample-Report.pdf](Sample-Report.pdf) for a synthetic example.

## 6. Enable Firebase and optional Gemini

The project owner completes this step locally. Stop the simulator first, then stop the demo with **Ctrl+C** in terminal 1. The existing Firebase project is `aqua-b0d9e` with the default Firestore database.

```bash
bash setup.sh
```

| Setup prompt | What to enter |
| --- | --- |
| Firebase Admin JSON | Full path to the private service-account JSON outside AquaLab. The account needs access to the project's default database. Setup checks the project ID and performs a read. |
| Gemini key | A fresh Google AI Studio key for AI interpretation. Press Enter for calculated reports only. If enabled, select a listed model or accept the default. Setup tests generation. |
| Station key | A private key of at least 20 printable ASCII characters. Set one for device access. Leave blank only for local testing. |

Setup saves private settings in `~/.config/aqualab/station.env`. Keep that file and the Admin JSON out of the distributable ZIP. Rotate any exposed key. Never place Firebase Admin or Gemini credentials in the frontend, firmware or Postman collection.

**Terminal 1** — start live services.

```bash
bash start.sh live
```

Open [the dashboard](http://localhost:5174). If you set a station key, click **Station access** and enter it. Verify [backend health](http://127.0.0.1:8000/health) shows `firebase` as `initialized`. Check that a new survey persists after a restart. Gemini receives numerical measurements and summary data for enabled reports. Photos stay out of Gemini and Firebase.

**Live mode writes simulator data to Firestore too.** Prefer demo mode for repeated tests. Stop idle simulators, avoid repeated full-history refreshes and monitor cloud quotas. To change credentials, stop the station, rerun setup and restart live mode.

## 7. Connect the physical boat

The package includes a reference client and API contract. The manufacturer supplies the onboard firmware, steering, camera and sensor integration. Use one controller per survey. Close the simulator before connecting the boat.

1. The launcher listens on the laptop. Provide a reachable authenticated HTTPS gateway to FastAPI on a trusted network. Restrict access to the assigned survey. Keep the dashboard preview and YOLO service local.
2. Give the controller the gateway URL, survey ID and `X-Station-Key`. The controller polls for commands, acknowledges each command, obtains the new `run_id` on start and fetches the route.
3. Follow each segment's `sampling_points` in `sample_index` order and use the planned connectors. At each stop, verify physical arrival locally, allow calibrated probes to settle and capture one surface photo.
4. Send `POST /api/telemetry/capture` with multipart fields `reading` (JSON text) and `image` (binary file). Keep the original packet and image until HTTP 200. Retry identical data after temporary failures. Complete the run only after all planned points are verified.
5. Demonstrate manual override, motor stop, link-loss handling, position accuracy and boundary clearance in supervised trials before field operation.

### Manufacturer reference files

| File | Use |
| --- | --- |
| [AquaLab-Boat-API-Guide.pdf](AquaLab-Boat-API-Guide.pdf) | Commands, payloads, Firestore structure and overall flow |
| [AquaLab-Hardware-Guide.pdf](AquaLab-Hardware-Guide.pdf) | Boat requirements and acceptance checks |
| [HARDWARE.md](HARDWARE.md) | Detailed controller contract and retry logic |
| [device/example.json](device/example.json) and [device/upload_point.py](device/upload_point.py) | Sample hardware packet and companion upload client |
| [AquaLab-Bench-Test.postman_collection.json](AquaLab-Bench-Test.postman_collection.json) | Optional API test. Import in Postman Desktop, start demo, send folder 01 requests in order and select a JPEG at Capture. |

## 8. Stop, restart and maintain

Stop any active survey from the dashboard and verify the boat is stationary. Press **Ctrl+C** in the simulator terminal, then in the station terminal. For the next session, run just one launcher command from AquaLab.

| Task | Command |
| --- | --- |
| Start a fresh demo | `bash start.sh demo` |
| Restart configured live services | `bash start.sh live` |
| Rebuild after frontend changes | `(cd frontend && npm run build)` |
| Run backend tests | `DEMO=true backend/.venv/bin/python -m unittest discover -s backend` |
| Run frontend tests | `(cd frontend && npm test)` |

## 9. Troubleshooting

| Symptom | What to check |
| --- | --- |
| Permission denied or virtual environment fails | Use a writable Linux directory under your home folder. Verify Python 3.12 and its venv module, then run `bash install.sh` there. |
| Port already in use | Stop older station, Vite or YOLO processes using 5174, 8000 or 8001. Start one launcher only. |
| Vite reports chunks larger than 500 kB | If the build ends with `built` and `Ready`, the size warning does not block launch. |
| Simulator keeps waiting | Check the full ID against Station, generate a route, then click Start. If a previous simulator was interrupted, stop the old mission before starting a new run. |
| Route rejected or no connector | Check for crossed edges or disconnected areas after applying the margin. Split disconnected sections into separate surveys. For too many points, increase spacing or sampling interval. |
| HTTP 401 or 404 | Check Station access, the active demo/live mode and the full survey ID. Demo IDs disappear on restart. |
| HTTP 409 | Check the active run, duplicate packet data and missing captures. Use the original packet for a retry. |
| HTTP 413 or 422 | Check the image limits, required fields, UTC timestamp, run ID and planned point ID. |
| HTTP 429 | Pause automatic requests. Respect `Retry-After` and check Firestore or Gemini quota before retrying. |
| HTTP 500, 502 or 503 | Read the final error in terminal 1. Check backend and detector health, Firebase permissions and quota. Correct the cause before pressing Retry. |
| No AI paragraph | Demo disables Gemini. Check the live configuration and model quota. The calculated report remains available. |

For additional details on caching, report calculations and project limits, see [PROJECT-NOTES.md](PROJECT-NOTES.md).
