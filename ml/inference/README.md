# Inference

The production inference pipeline is part of the backend so it uses the same
image storage, database and access control as reports:

- `backend/app/services/detection/preprocess.py`: Pillow validation, EXIF
  orientation and OpenCV BGR preprocessing.
- `backend/app/services/detection/model.py`: Ultralytics YOLO11n wrapper
  (PyTorch, CPU by default).
- `backend/app/services/detection/classes.py`: target classes and the model
  label map.
- `backend/app/services/detection/analysis.py`: confidence filtering,
  classification, box normalization and storage.

The API calls this pipeline with `POST /api/v1/reports/{report_id}/images/
{image_id}/analyze` and reports model capabilities with
`GET /api/v1/ai/capabilities`.
