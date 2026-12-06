"""
Train a custom YOLO11 road damage detection model (potholes, cracks, damaged surfaces).

Usage:
    python -m ai.train_road_damage --data ai/data.yaml --model yolo11n.pt --epochs 80
"""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

_DEFAULT_CFG = Path(__file__).resolve().parent.parent / ".yolo_config"
_DEFAULT_CFG.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("YOLO_CONFIG_DIR", str(_DEFAULT_CFG))

from ultralytics import YOLO


def train(
    data_yaml: Path,
    base_model: str,
    epochs: int,
    imgsz: int,
    batch: int,
    output_weights: Path,
) -> Path:
    if not data_yaml.exists():
        raise FileNotFoundError(f"Dataset YAML not found: {data_yaml}")

    model = YOLO(base_model)
    results = model.train(
        data=str(data_yaml),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        project="runs/road_damage",
        name="yolo11_road",
        exist_ok=True,
    )

    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    if not best_pt.exists():
        raise FileNotFoundError(f"Training completed, but best.pt not found at {best_pt}")

    output_weights.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_pt, output_weights)
    print(f"Saved trained road damage model to: {output_weights}")
    return output_weights


def main() -> None:
    parser = argparse.ArgumentParser(description="Train YOLO11 for road damage detection.")
    parser.add_argument("--data", type=Path, default=Path("ai/data.yaml"))
    parser.add_argument("--model", type=str, default="yolo11n.pt")
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("models/road_damage_yolo11n.pt"),
    )
    args = parser.parse_args()
    train(
        data_yaml=args.data,
        base_model=args.model,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        output_weights=args.output,
    )


if __name__ == "__main__":
    main()
