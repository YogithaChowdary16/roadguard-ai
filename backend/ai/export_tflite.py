"""
Export trained YOLO11 road damage weights (.pt) to Android TFLite format
and copy the model into the Flutter Android assets folder.

Usage:
    python -m ai.export_tflite --weights models/road_damage_yolo11n.pt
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


def export_to_tflite(
    weights_path: Path,
    flutter_assets_dir: Path,
    imgsz: int = 640,
    half: bool = False,
) -> Path:
    if not weights_path.exists():
        raise FileNotFoundError(
            f"Weights file not found: {weights_path}. Train or download a YOLO11 road damage .pt model first."
        )

    model = YOLO(str(weights_path))
    exported_path = Path(model.export(format="tflite", imgsz=imgsz, half=half))

    # Ultralytics may return a directory (`*_saved_model`) or direct `.tflite` file.
    tflite_file = exported_path
    if exported_path.is_dir():
        candidates = sorted(exported_path.glob("*.tflite"))
        if not candidates:
            raise FileNotFoundError(f"No .tflite file found inside {exported_path}")
        tflite_file = candidates[0]

    flutter_assets_dir.mkdir(parents=True, exist_ok=True)
    target = flutter_assets_dir / "road_damage_yolo11n.tflite"
    shutil.copy2(tflite_file, target)
    print(f"Exported and copied TFLite model to: {target}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Export YOLO11 .pt to Flutter Android TFLite.")
    parser.add_argument(
        "--weights",
        type=Path,
        default=Path("models/road_damage_yolo11n.pt"),
    )
    parser.add_argument(
        "--assets-dir",
        type=Path,
        default=Path("../flutter_app/android/app/src/main/assets"),
    )
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--half", action="store_true")
    args = parser.parse_args()
    export_to_tflite(
        weights_path=args.weights,
        flutter_assets_dir=args.assets_dir,
        imgsz=args.imgsz,
        half=args.half,
    )


if __name__ == "__main__":
    main()
