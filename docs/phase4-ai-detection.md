# Phase 4: AI-powered obstruction detection

Phase 4 adds a computer vision pipeline to PathAble AI. A signed-in report
owner can send a stored report image through a YOLO object detector. The API
stores the real model output and the web app shows the boxes on the photo.

The pipeline does **not**:

- create detections without model inference;
- use hardcoded or fake results;
- change a report's verification status;
- claim to detect classes that the model was not trained on.

## Pipeline

```
Report image (stored by Phase 3)
        |
        v
POST /api/v1/reports/{report_id}/images/{image_id}/analyze
        |
        v
Read image bytes from storage (LocalStorage, relative key)
        |
        v
Image validation and preprocessing (Pillow + OpenCV)
  - decode JPEG / PNG / WebP, verify file
  - apply EXIF orientation, convert to RGB
  - scale the longest side to 1600 px at most
  - convert to BGR numpy array
        |
        v
YOLO object detection (Ultralytics YOLO11n, PyTorch, CPU)
  - model loaded lazily, one shared detector per API process
  - confidence threshold 0.35, IoU 0.45, image size 640
        |
        v
Confidence filtering
  - drop boxes below the threshold
  - drop NaN or non-finite values
        |
        v
Bounding box generation
  - clamp to the image, drop empty boxes
  - store x, y, width, height as fractions of the image (0 to 1)
        |
        v
Obstruction classification
  - map the model label to a target obstruction class
  - labels with no target class (for example "person") are ignored
        |
        v
Detection result storage
  - report_image_analyses (one row per image, replaced on re-analysis)
  - image_detections (one row per stored box)
        |
        v
Frontend visualization
  - GET /api/v1/reports/{id} returns image.analysis
  - React draws boxes over the photo and lists each detection
```

## Model selection

| Item | Choice |
| ---- | ------ |
| Implementation | Ultralytics YOLO11, model `yolo11n.pt` (detection) |
| Python package | `ultralytics` 8.4.x (tested with 8.4.251) |
| Runtime | PyTorch 2.16.0+cpu, torchvision 0.29.2+cpu |
| Image libraries | OpenCV (opencv-python-headless) and Pillow |
| Weights | `ml/models/yolo11n.pt`, about 5.6 MB |
| Weights source | <https://github.com/ultralytics/assets/releases/tag/v8.3.0> |
| Weights SHA-256 | `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1` |
| Pretraining data | COCO 2017 detection set, 80 classes |
| Code and weights license | GNU AGPL-3.0 or Ultralytics Enterprise License |

### License check

- Ultralytics releases YOLO11 code, architectures and trained weights under
  **AGPL-3.0**. The Ultralytics license page states that AGPL-3.0 also covers
  models trained with its tools, and that closed-source or network use needs
  an Ultralytics Enterprise License or full AGPL-3.0 compliance for the whole
  application.
- Before production use, decide between these two options and record the
  decision. This repository does not include a license file yet.
- COCO annotations are published under CC BY 4.0. The COCO images come from
  Flickr with different Creative Commons licenses. PathAble AI uses the
  public COCO-pretrained weights only; it does not redistribute COCO images.
- Other YOLO families were considered:
  - YOLOX (Apache-2.0) has permissive code and weights but is older and has
    no current PyTorch/Ultralytics integration.
  - YOLOv5 and YOLOv8 are also AGPL-3.0.
  - YOLO-NAS has Apache-2.0 code but non-commercial weights.

## Target classes and support status

COCO has no pothole, damaged footpath, uneven surface, construction barrier,
pathway blockage or wheelchair ramp class. The API reports support honestly
through `GET /api/v1/ai/capabilities`.

| # | Class key | Label | Default status | Reason |
| - | --------- | ----- | -------------- | ------ |
| 1 | `potholes` | Potholes | `requires_training` | Not in COCO |
| 2 | `damaged_footpaths` | Damaged Footpaths | `requires_training` | Not in COCO |
| 3 | `uneven_walking_surfaces` | Uneven Walking Surfaces | `requires_training` | Not in COCO; needs ground-condition data |
| 4 | `construction_barriers` | Construction Barriers | `requires_training` | Not in COCO |
| 5 | `pedestrian_pathway_blockages` | Pedestrian Pathway Blockages | `requires_training` | Needs scene context and pathway data |
| 6 | `vehicles_blocking_footpaths` | Vehicles Blocking Footpaths | `supported` | COCO: car, bus, truck, motorcycle, bicycle |
| 7 | `other_detectable_obstacles` | Other Detectable Obstacles | `supported` | COCO: bench, suitcase, backpack, handbag, skateboard, umbrella, fire hydrant, parking meter |
| 8 | `missing_or_inaccessible_wheelchair_ramps` | Missing or Inaccessible Wheelchair Ramps | `not_supported` | Cannot be inferred reliably from an arbitrary photo; no prediction is made |

Notes:

- For `vehicles_blocking_footpaths`, the model detects the vehicle. It does
  not prove that the vehicle blocks the path. A person must check the photo.
- `missing_or_inaccessible_wheelchair_ramps` stays `not_supported` even when
  a custom label map is set. The API rejects label-map entries for it.
- Unmapped model labels (for example `person` or `dog`) are dropped and are
  not stored. They are not obstruction classes.

## Training pipeline and future classes

No labelled dataset is included. The training pipeline is in `ml/training/`:

- `ml/training/train.py`: fine-tunes a YOLO model with Ultralytics.
- `ml/training/data.example.yaml`: example dataset file for the classes that
  need training.
- `ml/data/README.md`: annotation layout, class names and dataset license
  rules.

To add a fine-tuned model:

1. Train with labelled images, for example
   `backend/.venv/Scripts/python ml/training/train.py --data ml/data/obstructions/data.yaml`.
2. Copy `best.pt` to `ml/models/<name>.pt` and set `YOLO_WEIGHTS_PATH` and
   `YOLO_MODEL_NAME`.
3. Create a JSON label map and set `AI_CLASS_MAP_PATH`, for example
   `{"pothole": "potholes", "damaged_footpath": "damaged_footpaths"}`.
   The map is added to the built-in COCO label map. A class that has at least
   one mapped model label changes to `supported` in the capabilities response.
4. Restart the API and check `GET /api/v1/ai/capabilities`.

The detector is behind the `Detector` protocol in
`backend/app/services/detection/model.py`, so another YOLO version or a
different detector runtime can replace `YoloDetector` without changes to the
API, storage or frontend.

## Database

Migration `0004_phase4_ai_detection` (revises `0003_case_insensitive_email`)
adds two tables:

| Table | Model | Purpose |
| ----- | ----- | ------- |
| `report_image_analyses` | `ReportImageAnalysis` | One completed inference run for one image: model name, version, license, source, weights SHA-256, threshold, original image size, inference time and detection count. `image_id` is unique, so a re-analysis replaces the old row. |
| `image_detections` | `ImageDetection` | One box per row: raw model label, obstruction class key, confidence, and normalized `bbox_x`, `bbox_y`, `bbox_width`, `bbox_height` (0 to 1). |

- Both tables use UUID primary keys and timezone-aware timestamps.
- Foreign keys cascade: deleting a report deletes its analyses and boxes.
- Check constraints keep confidence and boxes in range and image dimensions
  positive.
- An analysis row exists only after a real inference run. If the model is
  unavailable or inference fails, the API returns an error and writes nothing.
- Model weight files and image files stay on disk or in object storage. The
  database stores only metadata.

## API

| Method | Path | Auth | Description |
| ------ | ---- | ---- | ----------- |
| POST | `/api/v1/reports/{report_id}/images/{image_id}/analyze` | Owner + CSRF | Run YOLO inference on one stored image. Returns the stored analysis with boxes. Replaces an earlier analysis for that image. |
| GET | `/api/v1/ai/capabilities` | Cookie | Model name, runtime version, license, weights SHA-256, threshold, and each target class with `supported`, `requires_training` or `not_supported`. |

`GET /api/v1/reports/{id}`, `GET /api/v1/reports/mine` and `GET /api/v1/reports`
now include `images[].analysis`. `analysis` is `null` when the image has not
been analyzed. The Phase 3 upload response still returns `analysis: null`.

Errors for the analyze endpoint:

| Status | When |
| ------ | ---- |
| 401 | No valid session |
| 403 | CSRF check failed, or the user does not own the report |
| 404 | Report or image not found |
| 422 | The stored image cannot be decoded |
| 503 | Model weights or inference packages are missing, AI detection is disabled, or the class map is invalid |
| 500 | The model failed during inference |

## Security and limits

- Only the report owner can start analysis. Other signed-in users can read
  results only when they can read the report (active reports or their own).
- The analyze call needs the double-submit CSRF pair and a valid session.
- The model loads only from `YOLO_WEIGHTS_PATH`. No user input selects a
  model, weight file or label map.
- Input images pass the Phase 3 checks on upload. The analysis step decodes
  the stored bytes again with Pillow and verifies the image before inference.
- Box coordinates are clamped to the image, empty boxes are dropped, and the
  result count is capped by `YOLO_MAX_DETECTIONS` (default 25).
- Inference runs in a worker thread, and one lock per process serializes
  prediction to bound CPU and memory use.
- The API container runs with CPU-only PyTorch. `ml/models` is mounted
  read-only at `/app/models`.

## Limits and known gaps

- The default model detects vehicles and a small set of street objects. It
  does not detect potholes, damaged footpaths, uneven surfaces, construction
  barriers or pathway blockages. Those classes need a fine-tuned model and a
  labelled dataset.
- A vehicle box does not prove that a footpath is blocked. The UI tells users
  that AI results are hints, not proof.
- Analysis is started by the report owner. It is not an automatic step of the
  upload request, so uploads stay fast and a model failure cannot break report
  creation.
- There is no automatic status change and no crowdsourced verification in this
  phase.
- Results depend on photo quality, viewpoint and lighting.

## Verification (this environment)

- Backend: `pytest -q` passed 102 tests. Frontend: `npm test` passed 52
tests and `npm run build` passed.
- Real YOLO11n inference on `backend/tests/assets/bus.jpg` found `bus` at
  confidence 0.9406 and mapped it to `vehicles_blocking_footpaths`. The model
  also finds people in this photo, but `person` is not an obstruction class,
  so those labels were dropped. A blank white image produced zero detections.
- Live API container with the real database: analysis stored one bus box,
  re-analysis replaced the old row, results survived an API container
  restart, a non-owner got HTTP 403 for analysis and HTTP 200 for reading the
  active report, a guest got HTTP 403 without CSRF and HTTP 401 with a CSRF
  pair, blank image analysis stored zero boxes, and deleting the report
  removed image files, analyses and detections. Phase 2 login/session and
  Phase 3 report create, upload, image download, PATCH ownership and delete
  still worked.
- Browser check on the report details page: the box overlay and label
  (`bus 94%`) drew over the photo, the detection list showed
  `bus · Vehicles Blocking Footpaths` with confidence and model metadata,
  the owner button sent `POST .../analyze` and got HTTP 200, and the
  capabilities panel listed 8 classes in the three support groups.

## Tests

- `backend/tests/test_detection.py` covers the class registry and label map,
  preprocessing, box filtering and clamping, a real YOLO11n inference on
  `backend/tests/assets/bus.jpg` (bus detected, people ignored), a blank
  image with no detections, the analyze and capabilities endpoints, access
  control, the 503 missing-model path, corrupt stored image handling and
  cascade deletion. API behaviour tests use a clearly named test double; the
  real inference test and the real analyze endpoint test use the actual model.
- `backend/tests/test_migrations.py` checks revision
  `0004_phase4_ai_detection`, the new tables, constraints, indexes and
  cascade foreign keys.
- `frontend/src/features/reports/ReportDetailsPage.test.tsx` and
  `DetectionOverlay.test.tsx` cover detection boxes, detection lists, the
  owner-only analyze button, the error path, the no-objects message and the
  capabilities panel.
