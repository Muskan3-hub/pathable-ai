# Training pipeline

This folder holds the training pipeline for obstruction classes that the
pretrained COCO model cannot detect. No trained obstruction model and no
dataset are included. The production pipeline uses the pretrained YOLO11n
COCO weights for the supported classes only.

## Status of the classes

| Class | Pretrained COCO model | Needs fine-tuned model |
| ----- | --------------------- | ---------------------- |
| Potholes | No | Yes |
| Damaged Footpaths | No | Yes |
| Uneven Walking Surfaces | No | Yes |
| Construction Barriers | No | Yes |
| Pedestrian Pathway Blockages | No | Yes |
| Vehicles Blocking Footpaths | Yes (car, bus, truck, motorcycle, bicycle) | Optional |
| Other Detectable Obstacles | Yes (bench, suitcase, backpack, handbag, skateboard, umbrella, fire hydrant, parking meter) | Optional |
| Missing or Inaccessible Wheelchair Ramps | No | Not planned as a photo classifier; see docs |

## Steps to train a fine-tuned model

1. Collect and label images. Follow the layout and license rules in
   `ml/data/README.md`.
2. Copy `ml/training/data.example.yaml` to your dataset and set the paths and
   class names.
3. Train:

   ```bash
   backend/.venv/Scripts/python ml/training/train.py \
     --data ml/data/obstructions/data.yaml \
     --model yolo11n.pt \
     --epochs 100 \
     --imgsz 640 \
     --device cpu
   ```

   Use the same class names in the dataset and in the API class map.
4. Check the run metrics (precision, recall, mAP per class) on a validation
   set. Do not deploy a class with low recall as an automatic decision.
5. Copy `best.pt` to `ml/models/<name>.pt`.
6. Create a label map, for example `ml/models/class_map.json`:

   ```json
   {
     "pothole": "potholes",
     "damaged_footpath": "damaged_footpaths",
     "uneven_surface": "uneven_walking_surfaces",
     "construction_barrier": "construction_barriers",
     "pathway_blockage": "pedestrian_pathway_blockages"
   }
   ```

7. Set `YOLO_WEIGHTS_PATH`, `YOLO_MODEL_NAME` and `AI_CLASS_MAP_PATH` in
   `.env` (and the Docker model mount) and restart the API.
8. Call `GET /api/v1/ai/capabilities` to confirm which classes are now
   reported as `supported`.

## License

Ultralytics YOLO code and weights are AGPL-3.0. Fine-tuned weights are also
AGPL-3.0 by default. Check the Ultralytics license before deployment.
