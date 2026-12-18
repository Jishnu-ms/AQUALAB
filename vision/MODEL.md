# Floating waste detection

## Bundled model

AquaLab runs the nine-class checkpoint from [Jishnu-ms/YOLO11](https://github.com/Jishnu-ms/YOLO11/tree/529c2fc89672a75e135984a47ebc91e2b99d3412) on the station CPU. The supplied checkpoint is in `vision/models/best.pt`. The running FastAPI service loads its ONNX export from `vision/debris.onnx` and verifies the digest in `debris.sha256`. It never loads a pickle on startup. No GPU or PyTorch installation is required for normal use.

| File or identifier | Value |
| --- | --- |
| Repository commit | `529c2fc89672a75e135984a47ebc91e2b99d3412` |
| Git blob for best.pt | `723ea5c00cc50eb0ee32976bedf95b454317e2e4` |
| Checkpoint SHA-256 | `38a5c5ab19010341480416e4c4abaeccb81fc6a81a48fb25c12e96d674190edf` |
| ONNX SHA-256 | `e783ce7e2476ff199bf530d2d2cf0d12e686ed5c63f8009ec57d2b1bb53025c9` |
| Runtime ID | `YOLO11n-723ea5c0` |

Export used Ultralytics 8.4.244 and PyTorch 2.8.0 CPU, opset 17, batch 1, static 416 × 416 RGB input, no graph simplification and no embedded suppression. The station letterboxes the image and applies a 0.35 confidence threshold, per-class suppression at IoU 0.50 and a cap of 100 detections. It returns oriented pixel coordinates. Runtime preprocessing and suppression may yield different scores from the upstream PyTorch server. Check the model with representative camera frames, glare and viewing distances.

| ID | Name |
| --- | --- |
| 0 | aluminium can |
| 1 | carton |
| 2 | paper |
| 3 | plastic |
| 4 | plastic bag |
| 5 | plastic bottle |
| 6 | plastic container |
| 7 | plastic cup |
| 8 | plastic packaging |

AquaLab preserves the model label. Material grouping is a sorting aid. Paper is provisionally biodegradable. Plastics and aluminium are provisionally non-biodegradable. Cartons and ambiguous materials require inspection. Earlier binary label records remain readable.

## Inspect the local server

With the station running, use `curl http://127.0.0.1:8001/classes`. Direct `POST /predict` uses multipart field `file`. The station draws annotations in the browser from `xyxy` coordinates. It does not need annotated Base64 responses. The backend can also normalize the upstream service's `bbox` dictionary.

## Optional export in a separate environment

The packaged ONNX file is ready to use. To reproduce the conversion with the trusted checkpoint, use a separate environment with the versions above and ONNX installed. From the extracted root run

```python
from ultralytics import YOLO
model = YOLO("vision/models/best.pt")
print(model.names)
model.export(format="onnx", simplify=False, dynamic=False, opset=17,
             imgsz=416, batch=1, device="cpu", nms=False)
```

The new export appears beside the checkpoint. Check its labels, shape, predictions and SHA-256 before replacing the runtime file. Update the checksum, model ID and label order together if changing weights. Keep the original author and dataset attribution and review the applicable model, data and Ultralytics terms before distribution.
