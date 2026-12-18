# AquaLab | Automatic boat assignment

Use the hosted HTTPS API at `https://aqualab-jishnu.onrender.com`. This guide specifies the device protocol. The manufacturer supplies the firmware, navigation and local safety controls.

## Hosted simulator and Trash

For a browser demonstration, open **Station → Mission control → Mission controller → Hosted simulator**. Generate a route with 1–24 sampling points, choose speed and detector, then click **Start**. Each point uses a separate example JPEG from `test-images/` and four simulated sensor readings. The station saves these results with the selected survey. Use a separate survey for demonstrations to keep simulated data out of field reports. The hosted controller uses station access and never commands a physical device.

One hosted simulation can run at a time on the single web worker. Keep the station tab visible throughout. Pause and Stop allow an upload already in progress to finish. If the worker restarts, stop the interrupted run and start again. Earlier samples stay in survey history.

**Station → Delete survey** moves an inactive survey to **Trash**. After stopping an assigned device, wait for its acknowledgement. Restore keeps all data. Permanent deletion requires the exact survey ID and removes the survey, its execution, telemetry, commands, readings and linked archive photos. It does not remove paired devices, downloaded PDFs or the bundled example photos. If cleanup fails partway, reload Trash and choose **Finish deletion**.

## One-time pairing

1. The operator signs in using **Station access**, selects or creates a survey and opens **Station → Mission control → Mission controller**. Select **Real boat · automatic** for `boat-01` or **Simulator · automatic** for `sim-01`. Selection persists for this browser tab. Manual ID mode is available for older simulators.
2. Click **Create device key**. Copy the key once into the correct controller’s secure settings. Use one client per device. Keep the station key, Firebase credentials, Supabase secrets and cloud keys off the boat. The backend stores only a digest of each device key.
3. Configure the boat with its permanent ID, the HTTPS base URL and its own device key. Validate TLS certificates. Use the HTTP header `X-Device-Key` on every device request. Never put credentials into a URL or commit them to Git. If a key is lost, physically secure the device and stop its run before using **Replace device key**.
4. Send a heartbeat. When the station shows **Online · Idle**, the operator generates the route, selects a detector and clicks **Start**. A physical start requires confirmation. No survey ID is entered on the device.

## Device API

Prefix every path below with `/api/devices/boat-01` for hardware or `/api/devices/sim-01` for the automatic simulator. Send JSON unless specified. For route, status, progress, capture and completion add the header `X-Run-Id` with the current run ID.

| Method and path | Purpose |
|---|---|
| POST `/heartbeat` | Send `{"battery_percentage":85,"gps_status":"active"}` every 15 seconds. Both fields are optional. This also returns the assignment. After 45 seconds without contact the station treats the device as offline. |
| GET `/assignment` | Read the current state. Poll while active to receive commands without waiting for the next heartbeat. |
| POST `/accept` | Send `{"run_id":"…","command_id":"…"}` using the exact latest values. Use this for start, pause, resume and stop. |
| GET `/route` | Get only the accepted mission's route, including sampling points and connectors. |
| POST `/status` | Send GPS and system status for this survey. |
| POST `/progress` | Send `{"current_segment":0,"current_waypoint":0}`. Use waypoint 0 at each transect start and 1 at its end. |
| POST `/capture` | Send one multipart packet per point as described below. |
| POST `/complete` | Empty body after all captures and the final waypoint. The server verifies coverage and releases the device atomically. |

### Command handling

Heartbeat and assignment responses have this shape (illustrative values).

```json
{
  "device_id": "boat-01",
  "online": true,
  "status": "assigned",
  "mode": "autonomous",
  "survey_id": "exampleSurveyId",
  "run_id": "0123456789abcdef0123456789abcdef",
  "command": "start",
  "command_id": "exampleCommandId",
  "acknowledged": false
}
```

- **idle** means stay stopped. Survey and run IDs are null. **assigned** means check mode, readiness and operator authorization, then accept the current start within 90 seconds. A stale start becomes **expired**. The operator must stop and restart it. Never move on an expired or unacknowledged start.
- After acceptance download the route, verify it and recheck the current run and state before movement. Only a confirmed **running** state permits autonomous movement. In **guided** mode the operator steers. The web UI sends mission commands only.
- Deduplicate by run and command ID across reboots. The latest desired state takes precedence. Pause movement before acknowledging pause. Acknowledge resume and recheck the run before continuing. **stopping** takes priority. Stop locally before acknowledging stop. The device then returns to idle. Cancelling an unaccepted start releases it immediately.
- The backend keeps an accepted device reserved until completion or stop acknowledgement. If a device is lost, physically secure it first. The operator can issue Stop, then replace the key to release a stranded reservation. This does not stop physical motors.
- On reconnect, re-read the assignment. Never replay an earlier start or resume automatically after a reboot. If local progress cannot be reconciled, stay stopped and have the operator cancel and restart. A 401 requires checking the device key. On 409 check assignment and local state. Halt on lost communication, invalid positioning or unexpected state. Keep command handling independent of slow image uploads. Use a local emergency stop and independent supervision. The hosted API can sleep or be unreachable.

### Navigation

Follow each `segments[i]` start, its `sampling_points` sorted by `sample_index`, then the end. Follow `connectors[i]` to the next transect. The `navigation_waypoints` list omits sampling stops. Indices start at zero. GPS arrival and safe movement are the controller's responsibility.

## At each sampling location

1. Verify the GPS fix and acceptable positioning error locally. Synchronize the sensor MCU and camera using (survey_id, run_id, planned_sample_point_id). Stop at the point and wait for calibrated readings to settle. Record pH, TDS in ppm, turbidity in NTU, temperature in °C and a camera image at that location. Include actual coordinates, UTC time, device ID and heading in degrees [0,360).
2. Send POST /api/devices/boat-01/capture as multipart/form-data. Field reading is the JSON string shown in device/example.json with actual values. Field image is binary JPEG, PNG or WebP up to 8 MiB and 12 megapixels. A controller, phone or companion server must assemble both parts before upload. Use source "hardware", frame_source "camera" and device_id "boat-01". The simulator uses source "simulator".
3. The server validates point membership and active run. It does not verify physical arrival. YOLO must return a successful result before one paired document is created. The sample_id is deterministic for the survey, run and point. A valid zero-object result counts. Failed inference does not. Keep the original packet and frame locally until HTTP 200. Exactly repeating the request returns the existing sample_id. A changed packet for the same point returns 409. On 409 reconcile mission state and duplicates. On 429 stop automatic traffic and respect Retry-After. Back off on transient errors. Do not skip a failed point.
4. Send periodic POST /api/devices/boat-01/status. Example payload

       {"survey_id":"ID","latitude":8.524,"longitude":76.936,"heading":90,"battery_percentage":85,"gps_status":"active","sensor_status":"active","camera_status":"active","communication_status":"connected"}

5. POST /api/devices/boat-01/complete only after all planned captures. A 409 indicates incomplete coverage or a mission state conflict. Have the operator check the Station paired count and inspect missing points for the current run. Never count previous runs as current work.

The station-only legacy POST /api/telemetry/readings and POST /api/detections/analyze/{sample_id} remain for legacy clients and manual reanalysis. Separate submissions cannot satisfy the new paired completion check. Reanalysis overwrites the saved detection result and is labeled manual.

Before field use, independently validate GNSS accuracy, acceptable distance from the planned point, map and obstacle data, calibration, turn radius, emergency stop, communications loss and geofencing. An API response or a 2D route alone cannot establish navigability. The station is intended for supervised testing.

## Detector and archive

The operator selects the detector before starting. No new fields are required from the boat. The server snapshots the mode in `survey_execution` when it creates a run. Each planned point still uses one multipart capture with all four values and one photo. The boat never needs the Roboflow key. A successful comparison returns one selected result and one alternate. An unavailable detector returns an error so the device can keep the original packet and retry according to the rules above.

The live backend archives the original photograph in a private Supabase Storage bucket before acknowledging a paired sample. The boat sends one request as before. The backend records a path, sensor values and detector metadata in Firestore. The hardware never needs Firebase Admin, Supabase or model credentials. Keep the exact packet and image until the station acknowledges success. Retry temporary failures with backoff and observe HTTP 429. A storage failure leaves the point incomplete. Demo mode uses temporary files and resets on restart.

Cloud and comparison modes send an oriented copy to Roboflow. Local mode runs inference on the station. All live modes use Supabase Storage. Ensure photography and archiving are authorized at the site. Only deploy behind a secured gateway. The station report maps refer to camera positions and sensor sampling locations. They are unsuitable for navigation.

## Station integration and test client

Station requests use `X-Station-Key`. Only the operator can read `GET /api/station/devices/{device_id}` or issue a key with `POST /api/station/devices/{device_id}/pair` and `{"rotate":false}`. To replace the key, send `{"rotate":true}` after securing the boat. The JSON response contains `device_key` once. Mission control posts `{"command":"start","device_id":"boat-01"}` to `/api/surveys/{survey_id}/commands`. For pause, resume and stop it includes the current `run_id`. Firestore keeps the reservation at `devices/{device_id}`, the run at `survey_execution/{survey_id}` and command history in `boat_commands`. Heartbeat writes are coalesced to conserve quota. The physical boat never contacts Firestore directly.

For a simulator bench check, pair `sim-01` and run the following from the updated repository. The launcher prompts for the simulator key locally.

```bash
bash simulate-auto.sh
```

The simulator uses the included photos in sorted order, one per point, and synthetic sensor values. Keep the terminal open to receive successive missions. Use up to 24 points with the included images. Ctrl+C exits the simulator. Stop any interrupted mission in Mission control and reconnect to acknowledge Stop. Existing `bash simulate.sh --survey-id …` and `device/upload_point.py` remain station-only clients for manual-ID runs. Do not use them for automatically assigned missions.
