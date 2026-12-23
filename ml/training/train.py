"""Fine-tune a YOLO detection model on labelled obstruction images.

Run from the repository root after you install the backend dependencies:

    backend/.venv/Scripts/python ml/training/train.py \
        --data ml/data/obstructions/data.yaml \
        --model yolo11n.pt \
        --epochs 100 \
        --imgsz 640

The dataset is not included. See ml/data/README.md for the required layout,
class names and license rules.

Ultralytics YOLO and the trained weights are AGPL-3.0 (or an Ultralytics
Enterprise License). Check the license before you deploy a model.
"""
from __future__ import annotations

import argparse
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train a YOLO obstruction detector."
    )
    parser.add_argument(
        "--data",
        required=True,
        type=Path,
        help="Path to the dataset YAML file.",
    )
    parser.add_argument(
        "--model",
        default="yolo11n.pt",
        help="Model definition or starting weights (default: yolo11n.pt).",
    )
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--device", default="cpu")
    parser.add_argument(
        "--project",
        type=Path,
        default=Path("ml/training/runs"),
        help="Folder for training runs and weights.",
    )
    parser.add_argument("--name", default="obstruction-detector")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not args.data.is_file():
        raise SystemExit(f"Dataset file not found: {args.data}")

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise SystemExit(
            "Ultralytics is not installed. Install the backend dependencies."
        ) from exc

    model = YOLO(args.model)
    results = model.train(
        data=str(args.data),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project=str(args.project),
        name=args.name,
        exist_ok=True,
    )
    save_dir = Path(getattr(results, "save_dir", args.project / args.name))
    print(f"Training finished. Best weights: {save_dir / 'weights' / 'best.pt'}")


if __name__ == "__main__":
    main()
