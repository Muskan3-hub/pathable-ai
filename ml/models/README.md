# Model weights

Weight files are not committed. Download the default weights before you
start the API:

```bash
curl -L -o ml/models/yolo11n.pt \
  https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
```

| Field | Value |
| ----- | ----- |
| Model | YOLO11n (Ultralytics YOLO11, detection) |
| Runtime | Ultralytics Python package 8.4.x, PyTorch (CPU), OpenCV |
| Weight file | `yolo11n.pt` (about 5.6 MB) |
| SHA-256 | `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1` |
| Source | <https://github.com/ultralytics/assets/releases/tag/v8.3.0> |
| Training data | COCO 2017 detection set (80 classes) |
| Code and weights license | GNU AGPL-3.0 (or an Ultralytics Enterprise License) |

## License notes

- Ultralytics releases its code, YOLO11 architectures and trained weights
  under **AGPL-3.0**. This also applies to models trained with Ultralytics
  tools.
- If PathAble AI is distributed or offered as a network service, the project
  must meet the AGPL-3.0 terms (release the complete matching source) or hold
  an Ultralytics Enterprise License. Check this before production use.
- COCO annotations are published under CC BY 4.0. The COCO images come from
  Flickr with different Creative Commons licenses. COCO is used only to
  train the pretrained public weights. PathAble AI does not redistribute
  COCO images.

## What the default weights can and cannot detect

The COCO classes do not include potholes, damaged footpaths, uneven walking
surfaces, construction barriers or wheelchair ramps. The API therefore marks
those classes as `requires_training` or `not_supported` and never predicts
them with these weights. See `docs/phase4-ai-detection.md`.

## Adding a fine-tuned model

1. Train a YOLO detection model on labelled data (see `ml/training/`).
2. Copy the best weights to `ml/models/<name>.pt`.
3. Set `YOLO_WEIGHTS_PATH`, `YOLO_MODEL_NAME` and (in Docker) the compose
   volume mapping for the new file.
4. If the new model uses its own class names, write a JSON map, for example
   `{"pothole": "potholes", "broken_pavement": "damaged_footpaths"}`, and set
   `AI_CLASS_MAP_PATH` to that file. The map is added to the built-in COCO
   label map. Classes without a label stay `requires_training`.
