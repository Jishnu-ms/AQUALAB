# AquaLab – Software Usage & Hardware Integration Guide

## 1. Overview

AquaLab is an AI-enabled water pollution monitoring system designed
to operate a physical boat, collect water-quality measurements,
detect floating waste and generate pollution reports.

The software is already hosted online. No local installation,
Python execution or database setup is required for normal operation.

## 2. Software Access Links

- Dashboard:
  https://aqualab-jishnu.onrender.com

- Backend API Documentation:
  https://aqualab-jishnu.onrender.com/docs

- Backend Health Check:
  https://aqualab-jishnu.onrender.com/health

- GitHub Repository:
  https://github.com/Jishnu-ms/AQUALAB

- Hardware Integration Documentation:
  https://github.com/Jishnu-ms/AQUALAB/blob/main/HARDWARE.md

The hosted server may take some time to start when accessed
after a period of inactivity.

## 3. Available Controller Modes

### Hosted Simulator

- Used to test the software without physical hardware.
- Runs directly from the hosted website.
- No terminal commands or local installation are required.
- Generates simulated boat movement and water-quality readings.
- Uses bundled example images for waste detection.
- Supports up to 24 sampling points per survey.
- Only one hosted simulation can run at a time.
- Keep the dashboard tab open and visible during simulation.

### Real Boat – Automatic

- Used to connect and operate the actual physical boat.
- Uses the permanent device ID `boat-01`.
- The boat authenticates using its generated device key.
- Survey assignments are received automatically.
- No manual survey ID entry is required.
- All measurements and images are collected from real hardware.

### Simulator – Automatic

- Used to test the same automatic assignment mechanism
  implemented for the physical boat.
- Uses the permanent device ID `sim-01`.
- Requires a separate simulator device key.
- Runs using the following command from the repository:

  bash simulate-auto.sh

- The simulator waits for survey assignments automatically.
- This mode is optional for hardware integration testing.

### Manual ID Mode

- Provided for compatibility with older simulator clients.
- Requires manual survey ID configuration.
- Not recommended for the final physical boat.

## 4. Survey Modes

### Autonomous Mode

- The operator selects a water-body boundary on the map.
- The software generates a serpentine route automatically.
- Sampling points are generated along the route.
- The boat follows the GPS coordinates automatically.
- Measurements and images are collected at each sampling point.

### Guided Mode

- The operator controls the physical boat manually.
- The software manages survey commands and data collection.
- The operator guides the boat to the required sampling points.
- The boat collects and uploads measurements and images.
- The website does not directly provide motor steering controls.

## 5. How to Run a Hosted Simulation

1. Open https://aqualab-jishnu.onrender.com
2. Enter the station access key if prompted.
3. Create a new survey.
4. Select Autonomous or Guided mode.
5. Mark the water-body boundary on the map.
6. Create the survey.
7. Configure transect spacing and sampling interval.
8. Generate the route.
9. Open Station > Mission control.
10. Select Hosted simulator.
11. Select the simulation speed and waste detector.
12. Click Start.
13. Monitor boat movement, readings and waste detection.
14. Wait for survey completion.
15. Open Reports to generate and download the report.

Use separate surveys for simulated and real hardware data.

## 6. One-Time Real Boat Configuration

The manufacturer must configure the following values in the
ESP32 firmware.

| Configuration | Value |
|---|---|
| Backend URL | https://aqualab-jishnu.onrender.com |
| Device ID | boat-01 |
| Device Key | Provided privately by the project owner |
| Authentication Header | X-Device-Key |
| Communication Protocol | HTTPS |

The device ID is already defined in the software.

The device key is generated from Mission control by selecting
Real boat – automatic and clicking Create device key.

The key must be stored securely in the ESP32.

The same device key can be used for successive surveys.
No new key or manual survey ID is required for each survey.

The hardware must not contain Firebase, Supabase, Gemini,
Roboflow or station access credentials.

## 7. Real Boat Operating Procedure

1. Power on the physical boat.
2. Initialize the ESP32, camera, GPS, compass and sensors.
3. Connect the boat to the internet.
4. Authenticate with the hosted backend.
5. Send periodic heartbeat requests.
6. Wait for the dashboard to display Online and Idle.
7. Open the AquaLab dashboard.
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
18. The boat performs the survey.
19. Sensor readings and images are uploaded at each point.
20. The dashboard displays live survey results.
21. After completing all points, the boat stops safely.
22. The boat returns to Idle and waits for another survey.

No terminal commands are required during normal operation.

## 8. Data Required From the Physical Boat

| Data | Source |
|---|---|
| pH | pH sensor |
| TDS (ppm) | TDS sensor |
| Turbidity (NTU) | Turbidity sensor |
| Temperature (°C) | Temperature sensor |
| Latitude | GPS |
| Longitude | GPS |
| Heading | Compass |
| Surface image | ESP32-CAM |
| Battery percentage | Battery monitoring circuit |
| GPS status | GPS module |
| Sensor status | ESP32 |
| Camera status | ESP32-CAM |
| Communication status | ESP32 |
| Survey progress | ESP32 |
| Timestamp | UTC time |

## 9. Sampling Point Requirements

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

The boat must follow the generated route connectors between
survey lines.

Measurements must be collected at every planned sampling point,
not only at the boundary coordinates.

## 10. Hardware Communication APIs

Base URL:

https://aqualab-jishnu.onrender.com/api/devices/boat-01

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

Every device request must include the X-Device-Key header.

Route, status, progress, capture and completion requests must
also include the current X-Run-Id header.

The heartbeat must be sent every 15 seconds.

The device is considered offline after 45 seconds without contact.

The boat must retrieve the survey ID, run ID and command ID
automatically from the backend.

Refer to HARDWARE.md and the API documentation for exact
request formats and response structures.

## 11. Image and Sensor Data Upload

Endpoint:

POST /api/devices/boat-01/capture

Content type:

multipart/form-data

Required fields:

- reading: JSON containing sensor values and sampling information.
- image: Binary image captured by the ESP32-CAM.

Image requirements:

- Supported formats: JPEG, PNG and WebP.
- Maximum image size: 8 MiB.
- Maximum resolution: 12 megapixels.

The original sensor packet and image must be retained locally
until the backend returns HTTP 200.

If an upload fails temporarily, retry the same packet and image.
Do not skip failed sampling points.

The backend handles image storage and waste detection.

## 12. Survey Control Commands

| Command | Required Hardware Action |
|---|---|
| Start | Accept the assignment and begin the survey |
| Pause | Safely stop movement and suspend the survey |
| Resume | Continue the current survey |
| Stop | Safely terminate movement and survey execution |

The boat must acknowledge each command.

The boat must stop locally before acknowledging Pause or Stop.

Autonomous movement is permitted only after the backend confirms
that the assigned run is in the running state.

The boat must not automatically resume an old mission after
restarting or losing connectivity.

## 13. Waste Detection and Data Processing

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

## 14. Survey Deletion

- Inactive surveys can be deleted from the dashboard.
- Deleted surveys are moved to Trash.
- Surveys can be restored from Trash.
- Permanent deletion requires confirmation using the survey ID.
- Permanent deletion removes associated survey data and images.
- Active surveys must be stopped before deletion.
- Device credentials are not removed when a survey is deleted.

## 15. Important Hardware Integration Notes

- The frontend, backend and database are already developed.
- The manufacturer must develop compatible onboard firmware.
- The physical boat must communicate using the existing APIs.
- The boat must support automatic survey assignment.
- The permanent physical boat ID is boat-01.
- Device credentials must be stored securely.
- No survey ID should be hardcoded into the firmware.
- No database credentials are required on the physical boat.
- No local Python simulator is required for real boat operation.
- The boat must maintain internet connectivity.
- GPS accuracy must be validated before autonomous operation.
- All water-quality sensors must be calibrated.
- Actual GPS arrival must be verified by the firmware.
- Sensor readings and images must be uploaded together.
- The boat must support a local emergency stop.
- The boat must stop safely during communication loss.
- The boat must handle GPS failure and low battery safely.
- Obstacle avoidance and boundary clearance must be validated.
- The boat must not depend entirely on cloud commands for safety.
- Physical navigation and motor control are the responsibility
  of the hardware firmware.
- The hosted server may occasionally be unavailable.
- Supervised hardware testing is required before field operation.

## 16. Manufacturer Deliverables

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

## 17. Expected Final Workflow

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
Automatic Navigation and Sampling
    |
Upload Sensor Readings and Images
    |
Live Monitoring and Waste Detection
    |
Survey Completion
    |
Generate Pollution Report

## 18. Final Integration Note

The hosted simulator, survey execution and survey deletion
features are working.

The existing software is ready for hardware integration.

The manufacturer does not need to recreate the dashboard,
backend, database or AI processing system.

The manufacturer must implement compatible ESP32 firmware
according to the existing hardware API contract.

Additional software adjustments, if required, will be identified
during physical hardware integration and supervised field testing.
