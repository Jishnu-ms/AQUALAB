# Integration handoff | Controller and ESP32-CAM

These are software contracts, not flashed firmware. Open /docs on the FastAPI server for request schemas. The bundled launcher binds to loopback. For a real device, deploy FastAPI behind an authenticated HTTPS gateway on a trusted network with a reachable hostname. Set a private station key and provide it as X-Station-Key. Limit access to the assigned survey at the gateway. Do not distribute Firebase credentials or the Gemini key to the device. Do not use Vite preview as a public production server.

## Assignment and movement

Provision the controller with the API URL and a survey ID. Use only one controller for a survey. Close the simulator before connecting a boat. Poll GET /api/boat/{survey_id}/commands/pending. Process commands in order, deduplicate command_id across reboots, reject stale instructions and prioritize stop. PATCH /api/boat/commands/{command_id}/ack with {"status":"received"} and later completed or failed. The start command carries run_id. GET /api/surveys/{survey_id}/execution also supplies it. Do not reuse an earlier run ID. Validate the assignment and current execution on reconnect.

Fetch GET /api/boat/{survey_id}/route. Follow each segments[i] start, its sampling_points sorted by sample_index, then the end. Take connectors[i] to the next start. The navigation_waypoints list omits sampling stops. Report endpoint progress via POST /api/boat/{survey_id}/progress with {"current_segment":0,"current_waypoint":0} at start and waypoint 1 at end. Both indices are zero-based. In guided mode the operator steers. Software mission commands do not operate motors.

## At each sampling location

1. Verify the GPS fix and acceptable positioning error locally. Synchronize the sensor MCU and camera using (survey_id, run_id, planned_sample_point_id). Stop at the point and wait for calibrated readings to settle. Record pH, TDS in ppm, turbidity in NTU, temperature in °C and a camera image at that location. Include actual coordinates, UTC time, device ID and heading in degrees [0,360).
2. Send POST /api/telemetry/capture as multipart/form-data. Field reading is the JSON string shown in device/example.json with actual values. Field image is binary JPEG, PNG or WebP up to 8 MiB and 12 megapixels. A controller, phone or companion server must assemble both parts before upload. The device/upload_point.py reference client accepts a packet path and frame path with optional --base URL. It reads STATION_KEY from the environment.
3. The server validates point membership and active run. It does not verify physical arrival. YOLO must return a successful result before one paired document is created. The sample_id is deterministic for the survey, run and point. A valid zero-object result counts. Failed inference does not. Keep the original packet and frame locally until HTTP 200. Exactly repeating the request returns the existing sample_id. A changed packet for the same point returns 409. On 409 reconcile mission state and duplicates. On 429 stop automatic traffic and respect Retry-After. Back off on transient errors. Do not skip a failed point.
4. Send periodic POST /api/telemetry/status. Example payload

       {"survey_id":"ID","latitude":8.524,"longitude":76.936,"heading":90,"battery_percentage":85,"gps_status":"active","sensor_status":"active","camera_status":"active","communication_status":"connected"}

5. POST /api/boat/{survey_id}/complete only after all planned captures. A 409 indicates incomplete coverage or a mission state conflict. Compare GET /api/telemetry/readings/{survey_id} filtered by run_id against the route IDs. Never count previous runs as current work.

The original POST /api/telemetry/readings and POST /api/detections/analyze/{sample_id} remain for legacy clients and manual reanalysis. Separate submissions cannot satisfy the new paired completion check. Reanalysis overwrites the saved detection result and is labeled manual.

Before field use, independently validate GNSS accuracy, acceptable distance from the planned point, map and obstacle data, calibration, turn radius, emergency stop, communications loss and geofencing. An API response or a 2D route alone cannot establish navigability. The station is intended for supervised testing.

## Detector and archive

The operator selects the detector before starting. No new fields are required from the boat. The server snapshots the mode in `survey_execution` when it creates a run. Each planned point still uses one multipart capture with all four values and one photo. The boat never needs the Roboflow key. A successful comparison returns one selected result and one alternate. An unavailable detector returns an error so the device can keep the original packet and retry according to the rules above.

The live backend archives the original photograph in a private Supabase Storage bucket before acknowledging a paired sample. The boat sends one request as before. The backend records a path, sensor values and detector metadata in Firestore. The hardware never needs Firebase Admin, Supabase or model credentials. Keep the exact packet and image until the station acknowledges success. Retry temporary failures with backoff and observe HTTP 429. A storage failure leaves the point incomplete. Demo mode uses temporary files and resets on restart.

Cloud and comparison modes send an oriented copy to Roboflow. Local mode runs inference on the station. All live modes use Supabase Storage. Ensure photography and archiving are authorized at the site. Only deploy behind a secured gateway. The station report maps refer to camera positions and sensor sampling locations. They are unsuitable for navigation.
