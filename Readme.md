# AquaLab – Software Usage & Hardware Integration Guide

## 1. Overview

AquaLab is an AI-enabled water pollution monitoring system designed to operate a physical boat, collect water-quality measurements, detect floating waste and generate pollution reports.

The software supports online operation through the hosted dashboard and local execution for development, API testing and hardware integration.

The frontend, backend, database and AI processing systems are already developed.

## 2. Software Access Links

| Resource | Link |
|---|---|
| Hosted Dashboard | https://aqualab-jishnu.onrender.com |
| Backend Health Check | https://aqualab-jishnu.onrender.com/health |
| GitHub Repository | https://github.com/Jishnu-ms/AQUALAB |
| Hardware API Documentation | https://github.com/Jishnu-ms/AQUALAB/blob/main/HARDWARE.md |

No local installation is required for normal hosted operation.

The hosted server may take some time to start after a period of inactivity.

## 3. Software Architecture

The software consists of the following components:

| Component | Technology |
|---|---|
| Frontend | React + Vite |
| Backend | FastAPI |
| Database | Firebase Firestore |
| Image Storage | Supabase Storage |
| Waste Detection | YOLO11 / Roboflow |
| AI Report Generation | Gemini |
| Mapping | Leaflet |
| Cloud Hosting | Render |
| Version Control | GitHub |

The physical boat communicates with the FastAPI backend through HTTPS.

The backend manages survey assignments, route generation, commands, sensor data storage, image processing and report generation.

The physical boat does not communicate directly with Firebase or Supabase.

## 4. Available Controller Modes

### Hosted Simulator

- Used to test the software without physical hardware.
- Runs directly from the website.
- No terminal commands or local installation are required.
- No device key is required.
- Generates simulated boat movement and water-quality readings.
- Uses bundled example images for waste detection.
- Supports up to 24 sampling points per survey.
- Only one hosted simulation can run at a time.
- Keep the dashboard tab open and visible during simulation.

### Real Boat – Automatic

- Used to connect and operate the actual physical boat.
- Uses the permanent device ID `boat-01`.
- The boat authenticates using its registered device key.
- Survey assignments are received automatically.
- No manual survey ID entry is required.
- All measurements and images are collected from real hardware.
- No local Python execution is required.

## 5. Survey Modes

### Autonomous Mode

- The operator selects a water-body boundary on the map.
- The software generates a serpentine route automatically.
- Sampling points are generated along the route.
- The boat follows the GPS coordinates automatically.
- Measurements and images are collected at each sampling point.
- The onboard firmware handles navigation and motor control.

### Guided Mode

- The operator controls the physical boat manually.
- The software manages survey commands and data collection.
- The operator guides the boat to the required sampling points.
- The boat collects and uploads measurements and images.
- The website does not directly provide motor steering controls.

## 6. Running the Hosted Simulator

1. Open https://aqualab-jishnu.onrender.com
2. Enter the station access key if prompted.
3. Create a new survey.
4. Select Autonomous or Guided mode.
5. Mark the water-body boundary on the map.
6. Create the survey.
7. Configure transect spacing and sampling interval.
8. Generate the route.
9. Ensure the route contains no more than 24 sampling points.
10. Open Station > Mission control.
11. Select Hosted simulator.
12. Select the simulation speed and waste detector.
13. Click Start.
14. Monitor boat movement, readings and waste detection.
15. Wait for survey completion.
16. Open Reports to generate and download the report.

Use separate surveys for simulated and real hardware data.

## 7. Cloning and Running AquaLab Locally

Local installation is optional.

It is useful for inspecting the source code, accessing FastAPI documentation, testing APIs and developing hardware integration.

### 7.1 Prerequisites

- Linux Mint or Ubuntu
- Git
- Python 3.12
- Python venv
- Node.js 22 or 24
- npm
- Bash
- Internet connection

A dedicated GPU is not required.

### 7.2 Clone the Repository

Open a terminal and run:

    git clone https://github.com/Jishnu-ms/AQUALAB.git
    cd AQUALAB

GitHub repository access may be required if the repository is private.

### 7.3 Install Dependencies

Run the following command from the AQUALAB directory:

    bash install.sh

The installer:

- Creates the Python virtual environment.
- Installs backend dependencies.
- Installs frontend dependencies.
- Builds the React application.
- Prepares the local services.

Installation is required only once.

### 7.4 Start the Software in Demo Mode

Run:

    bash start.sh demo

Keep the terminal running.

Demo mode does not require Firebase, Supabase or Gemini credentials for the local demonstration.

Demo data is temporary and may disappear when the backend is stopped.

### 7.5 Open the Local Services

| Service | URL |
|---|---|
| React Dashboard | http://localhost:5174 |
| FastAPI Swagger Documentation | http://localhost:8000/docs |
| FastAPI ReDoc | http://localhost:8000/redoc |
| OpenAPI Schema | http://localhost:8000/openapi.json |
| Backend Health Check | http://localhost:8000/health |
| YOLO Health Check | http://localhost:8001/health |

The FastAPI documentation links require documentation to be enabled in the local backend configuration.

### 7.6 Using FastAPI Documentation

Open:

http://localhost:8000/docs

Swagger UI allows the manufacturer to:

- View available API endpoints.
- Inspect HTTP methods.
- Understand request parameters.
- Inspect JSON request formats.
- View response schemas.
- Test API requests.
- Understand authentication requirements.

The hosted production deployment may have Swagger documentation disabled.

The complete hardware API contract is also available at:

https://github.com/Jishnu-ms/AQUALAB/blob/main/HARDWARE.md

### 7.7 Stop and Restart Local Services

Press Ctrl+C in the terminal to stop the software.

To restart the software:

    bash start.sh demo

To download future source code updates:

    git pull origin main

Reinstall dependencies or rebuild the application if required by the update.

There is no need to reinstall dependencies every time the software is started.

### 7.8 Local Live Mode (Optional)

Local live mode is intended for the project owner and requires private cloud credentials.

Run:

    bash setup.sh

Complete the configuration prompts and start the live services:

    bash start.sh live

The manufacturer does not need to configure local live mode when using the existing hosted backend.

## 8. One-Time Real Boat Configuration

The manufacturer must configure the following values in the onboard ESP32 firmware.

| Configuration | Value |
|---|---|
| Backend URL | https://aqualab-jishnu.onrender.com |
| Device ID | boat-01 |
| Device Key | Provided privately by the project owner |
| Authentication Header | X-Device-Key |
| Communication Protocol | HTTPS |

The device ID `boat-01` is already defined in the software.

The device key authenticates the physical boat with the backend.

### Generating the Device Key

1. Open the hosted dashboard.
2. Enter the station access key.
3. Select or create a survey.
4. Open Station > Mission control.
5. Select Real boat – automatic.
6. Click Create device key.
7. Copy the generated key securely.
8. Configure the key in the ESP32 firmware.

If a valid device key already exists, use the existing key.

The device key is displayed when generated and must be stored securely.

The same device key can be used for successive surveys.

No new key or manual survey ID is required for each survey.

The physical boat must not contain Firebase Admin, Supabase, Gemini, Roboflow or station access credentials.

## 9. Real Boat Operating Procedure

1. Power on the physical boat.
2. Initialize the ESP32, camera, GPS, compass and sensors.
3. Connect the boat to the internet.
4. Authenticate with the hosted backend.
5. Send periodic heartbeat requests.
6. Open the AquaLab dashboard.
7. Confirm that the boat displays Online and Idle.
8. Create a new survey.
9. Select Autonomous or Guided mode.
10. Mark the required water-body boundary.
11. Generate the survey route.
12. Select Real boat – automatic in Mission control.
13. Select the required waste detector.
14. Click Start and confirm the physical boat operation.
15. The boat automatically receives the survey assignment.
16. The boat acknowledges the Start command.
17. The boat downloads the route and sampling points.
18. The boat verifies the assigned run and route.
19. The boat performs the survey.
20. Measurements and images are uploaded at each sampling point.
21. The dashboard displays live survey results.
22. After completing all required points and waypoints, the boat stops safely.
23. The boat reports survey completion.
24. The boat returns to Idle and waits for another survey.

No terminal commands or local backend execution are required during normal physical boat operation.

## 10. Data Required From the Physical Boat

| Data | Hardware Source |
|---|---|
| pH | pH sensor |
| TDS (ppm) | TDS sensor |
| Turbidity (NTU) | Turbidity sensor |
| Temperature (°C) | Temperature sensor |
| Latitude | GPS module |
| Longitude | GPS module |
| Heading | Compass module |
| Surface image | ESP32-CAM |
| Battery percentage | Battery monitoring circuit |
| GPS status | GPS module |
| Sensor status | ESP32 |
| Camera status | ESP32-CAM |
| Communication status | ESP32 |
| Survey progress | ESP32 |
| Timestamp | UTC time |

## 11. Sampling Point Requirements

At every planned sampling point, the boat must:

1. Reach the specified GPS location safely.
2. Verify its actual position.
3. Stop and allow the sensor readings to stabilize.
4. Measure pH, TDS, turbidity and temperature.
5. Capture one water-surface image.
6. Associate the readings and image with the same sampling point.
7. Upload the readings and image together.
8. Wait for successful acknowledgement from the backend.
9. Proceed to the next sampling point.

The boat must follow the generated route connectors between survey lines.

Measurements must be collected at every planned sampling point, not only at the boundary coordinates.

The boat must verify physical arrival independently using GPS.

The backend cannot verify whether the boat has physically reached the correct sampling location.

## 12. Hardware Communication APIs

### Backend Base URL

https://aqualab-jishnu.onrender.com

### Physical Boat API Base URL

https://aqualab-jishnu.onrender.com/api/devices/boat-01

### Available Device Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /heartbeat | Report availability and receive assignment |
| GET | /assignment | Retrieve survey and command information |
| POST | /accept | Acknowledge commands |
| GET | /route | Download the assigned survey route |
| POST | /status | Upload GPS and hardware status |
| POST | /progress | Update navigation progress |
| POST | /capture | Upload paired readings and image |
| POST | /complete | Complete the survey |

### Authentication

Every device request must include:

    X-Device-Key: YOUR_DEVICE_KEY

Route, status, progress, capture and completion requests must also include:

    X-Run-Id: CURRENT_RUN_ID

The boat must retrieve the survey ID, run ID and command ID automatically from the backend.

These values must not be hardcoded.

### Heartbeat Requirements

- Send a heartbeat every 15 seconds.
- Include battery percentage and GPS status when available.
- The device is considered offline after 45 seconds without contact.
- The boat must remain stationary while Idle.
- The boat must not move on an expired or unacknowledged assignment.

Refer to the hardware API documentation for exact request formats and response structures:

https://github.com/Jishnu-ms/AQUALAB/blob/main/HARDWARE.md

## 13. Image and Sensor Data Upload

### Endpoint

    POST /api/devices/boat-01/capture

### Content Type

    multipart/form-data

### Required Fields

- `reading`: JSON text containing sensor values and sampling information.
- `image`: Binary image captured by the ESP32-CAM.

The reading must include the current survey, run, planned sampling point, actual GPS coordinates, timestamp and required sensor measurements.

For physical hardware, use:

    source: hardware
    frame_source: camera
    device_id: boat-01

Follow the exact payload schema provided in the hardware API documentation.

### Image Requirements

- Supported formats: JPEG, PNG and WebP.
- Maximum image size: 8 MiB.
- Maximum image resolution: 12 megapixels.
- One image must be captured for every planned sampling point.

### Upload Handling

- Retain the original sensor packet and image locally until HTTP 200 is received.
- Retry the same original packet and image after temporary failures.
- Do not skip failed sampling points.
- Respect Retry-After when HTTP 429 is returned.
- Do not complete the survey until every required capture is accepted.

The backend handles image storage and waste detection.

## 14. Survey Control Commands

| Command | Required Hardware Action |
|---|---|
| Start | Accept the assignment and begin the survey |
| Pause | Safely stop movement and suspend the survey |
| Resume | Continue the current survey after authorization |
| Stop | Safely terminate movement and survey execution |

The boat must acknowledge every command.

The boat must stop locally before acknowledging Pause or Stop.

Autonomous movement is permitted only after the backend confirms that the assigned run is in the running state.

The boat must not automatically resume an old mission after restarting or losing connectivity.

Command handling must continue independently of slow image uploads.

## 15. Waste Detection and Data Processing

The software handles:

- Biodegradable waste detection.
- Non-biodegradable waste detection.
- Image archiving.
- Sensor data storage.
- Water-quality analysis.
- Pollution heatmap generation.
- Waste detection visualization.
- AI-assisted report generation.
- PDF report export.
- CSV data export.

The ESP32 does not need to run YOLO or any AI model.

The hardware only needs to capture and transmit the required data.

The backend stores sensor readings and detection results in Firebase Firestore.

Captured images are archived in Supabase Storage in live mode.

## 16. Reviewing Survey Results

### Station

Displays live boat position, survey progress, hardware status, routes and sampling points.

### Samples

Displays collected water-quality readings and allows CSV export.

### Vision

Displays floating waste detection results, predicted waste categories, confidence scores and detection boxes.

### Reports

Generates pollution analysis and allows PDF report download.

The generated report is a monitoring and analysis tool. It does not independently certify water safety.

### AQUA AI

Open **Reports**, generate a report, then select **AQUA AI** in the lower right.
Ask about water pollution or the displayed survey. Try “Which hotspots should I recheck?”,
“Show sample #1” or “What can cause high turbidity?”.
Regenerate after new readings or if the report expires. The server keeps up to 12
report snapshots for an hour. Closing the bubble preserves the current conversation.
Switching surveys or leaving Reports clears the visible chat.

The station answers common measurement, detection and cleanup questions locally.
For explanations it uses the existing backend `GEMINI_API_KEY` and `GEMINI_MODEL`.
Gemini receives the question, a prior question for short follow-ups and selected
report statistics. The station excludes photos, GPS coordinates, identifiers and
survey names from those statistics. Keep private information out of your messages.

Chat allows one Gemini call at a time, two attempts per rolling minute and
`AQUA_AI_DAILY_LIMIT` attempts per UTC day (default 12, set 0 for local answers only).
Identical explanations are cached for up to 30 minutes per report and context.
These limits and caches are in memory per worker and reset on restart. Reports
and chat share provider quota. Chat backs off for five minutes after a Gemini 429.
Survey calculations remain available without Gemini.

## 17. Survey Deletion

- Inactive surveys can be deleted from the dashboard.
- Deleted surveys are moved to Trash.
- Surveys can be restored from Trash.
- Permanent deletion requires confirmation using the survey ID.
- Permanent deletion removes associated survey data and archived images.
- Active surveys must be stopped before deletion.
- Wait for the assigned device to acknowledge Stop.
- Device credentials are not removed when a survey is deleted.
- Downloaded PDF reports are not removed.

## 18. Important Hardware Integration Notes

### Software Integration

- The frontend, backend and database are already developed.
- The manufacturer must develop compatible onboard firmware.
- The physical boat must communicate using the existing APIs.
- The boat must support automatic survey assignment.
- The permanent physical boat ID is boat-01.
- Device credentials must be stored securely.
- No survey ID should be hardcoded into the firmware.
- No database credentials are required on the physical boat.
- No local Python simulator is required for real boat operation.
- HTTPS certificates must be validated.
- The boat must maintain internet connectivity.

### Navigation and Data Collection

- GPS accuracy must be validated before autonomous operation.
- All water-quality sensors must be calibrated.
- Actual GPS arrival must be verified by the firmware.
- Sensor readings and images must be uploaded together.
- Route connectors must be followed safely.
- Navigation and motor control are the responsibility of the onboard firmware.
- Obstacle avoidance and boundary clearance must be validated.
- The generated route alone does not guarantee safe navigation.

### Safety Requirements

- The boat must support a local emergency stop.
- The boat must stop safely during communication loss.
- The boat must handle GPS failure and low battery safely.
- The boat must remain stationary during unexpected mission states.
- The boat must not depend entirely on cloud commands for safety.
- The hosted server may occasionally be unavailable.
- Supervised hardware testing is required before field operation.

## 19. Troubleshooting

| Problem | Recommended Action |
|---|---|
| Hosted website takes time to load | Wait for the Render service to start |
| Boat appears offline | Check internet, heartbeat requests and device credentials |
| Boat remains Idle | Check survey assignment and selected controller mode |
| Route is unavailable | Generate the route before starting |
| Too many sampling points | Increase transect spacing or sampling interval |
| HTTP 401 | Verify the device key |
| HTTP 409 | Check the active run, assignment and duplicate packets |
| HTTP 413 | Reduce image size |
| HTTP 422 | Verify the request payload and required fields |
| HTTP 429 | Respect Retry-After and reduce request frequency |
| HTTP 500/502/503 | Check backend availability and retry safely |
| Local installation fails | Verify Python, Node.js and required dependencies |
| Local Swagger page is unavailable | Check whether FastAPI documentation is enabled |
| Missing survey captures | Check the current run's paired sampling count |

## 20. Manufacturer Deliverables

The manufacturer must provide a physical boat capable of:

- Connecting to the hosted backend automatically.
- Authenticating using its registered device credentials.
- Receiving automatically assigned surveys.
- Downloading geographic routes and sampling points.
- Performing autonomous and guided surveys.
- Collecting accurate water-quality measurements.
- Capturing water-surface images.
- Uploading paired measurements and images.
- Transmitting live GPS position and hardware status.
- Handling Start, Pause, Resume and Stop commands.
- Completing surveys and returning to Idle automatically.
- Operating safely during hardware or communication failures.

## 21. Hardware Integration Acceptance Test

Before final delivery, demonstrate the following:

- [ ] Boat connects to the hosted backend.
- [ ] Dashboard displays Online and Idle.
- [ ] Survey is assigned automatically.
- [ ] Boat downloads the generated route.
- [ ] Boat follows the required GPS coordinates.
- [ ] Boat reaches every planned sampling point.
- [ ] All four water-quality measurements are collected.
- [ ] One image is captured at each sampling point.
- [ ] Readings and images are uploaded together.
- [ ] Live GPS position appears on the dashboard.
- [ ] Waste detection results appear in the software.
- [ ] Start command works.
- [ ] Pause command works.
- [ ] Resume command works.
- [ ] Stop command works.
- [ ] Emergency stop works.
- [ ] Communication-loss handling works.
- [ ] Survey completion is reported correctly.
- [ ] Boat returns to Idle after completion.
- [ ] A second survey can start without restarting the boat.
- [ ] Pollution report can be generated from collected data.

## 22. Expected Final Workflow

    Power on Boat
          |
    Connect to Internet
          |
    Authenticate with Hosted Backend
          |
    Wait for Survey Assignment
          |
    Open AquaLab Dashboard
          |
    Create Survey and Generate Route
          |
    Select Real Boat and Press Start
          |
    Receive and Acknowledge Assignment
          |
    Download Route and Sampling Points
          |
    Navigation and Sampling
          |
    Upload Sensor Readings and Images
          |
    Live Monitoring and Waste Detection
          |
    Survey Completion
          |
    Generate Pollution Report
          |
    Return to Idle

## 23. Final Integration Note

The hosted simulator, survey execution and survey deletion features are working.

The existing software is ready for hardware integration.

The manufacturer does not need to recreate the dashboard, backend, database or AI processing system.

The manufacturer must implement compatible ESP32 firmware according to the existing hardware API contract.

The physical boat should operate directly through the hosted software without manual survey ID entry, local Python execution or repeated credential configuration.

Additional software adjustments, if required, will be identified during physical hardware integration and supervised field testing.
