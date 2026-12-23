# Datasets for obstruction detection

No training dataset is included in this repository. COCO weights cannot
detect potholes, damaged footpaths, uneven surfaces or construction barriers,
so the project needs labelled data for those classes.

## Classes that need labelled data

| Obstruction class | Suggested label name | What to annotate |
| ----------------- | -------------------- | ---------------- |
| Potholes | `pothole` | The full hole, including the broken edge |
| Damaged Footpaths | `damaged_footpath` | Cracks, broken slabs, missing paving |
| Uneven Walking Surfaces | `uneven_surface` | Raised or loose paving, level changes |
| Construction Barriers | `construction_barrier` | Fences, hoardings, barriers, cones blocking a path |
| Pedestrian Pathway Blockages | `pathway_blockage` | Objects or debris across a walking route |
| Missing or Inaccessible Wheelchair Ramps | `ramp_problem` | Annotate a ramp only when it is visible. Keep a separate "no ramp visible" label and do not use it for automatic decisions. |

Vehicles and the small set of COCO street objects are already covered by the
pretrained model. Add data for them only if the street-scene accuracy is too
low.

## Provenance and licensing rules

Before you add a dataset:

1. Record the dataset name, version, URL, download date and license in
   `docs/phase4-ai-detection.md` or a new file under `ml/data/`.
2. Check that the license allows training and commercial use. Do not use
   images without a clear license.
3. Keep the source credit and license text with the data.
4. Remove faces and licence plates when local privacy law requires it.
5. Do not put personal photos from reports into a public dataset without
   explicit consent.

Datasets to evaluate (check the license before you use them):

- Road damage: RDD2022 (Road Damage Dataset) and the Pothole-600 / Pothole
  image datasets on public research repositories.
- Footpath and pavement defects: search for open "pavement distress" or
  "sidewalk defect" datasets with an explicit open license.
- Construction barriers: no common public set. Collect street-level photos
  with a clear license, or use a general open object dataset that includes
  barriers and cones.

Record the license of every dataset you actually use. Do not write "public
internet images" as a license.

## YOLO dataset layout

```text
ml/data/<dataset-name>/
├── images/
│   ├── train/
│   └── val/
├── labels/
│   ├── train/
│   └── val/
└── data.yaml
```

YOLO labels are one `.txt` file per image. Each line is
`class_id x_center y_center width height` with values from 0 to 1.

`ml/training/data.example.yaml` shows a `data.yaml` for the five classes
that need training.
