# YOLO11 Road Damage Model Weights

Place your trained YOLO11 road damage model weights here:

- `road_damage_yolo11n.pt` (PyTorch weights used by the FastAPI server)

## How to Train & Export

1. Prepare a road damage dataset in YOLO format (e.g., **RDD2022** or a Roboflow pothole/crack dataset) matching `backend/ai/data.yaml`.
2. Train YOLO11:
   ```bash
   cd backend
   python -m ai.train_road_damage --data ai/data.yaml --model yolo11n.pt --epochs 80
   ```
3. Export for on-device Android detection (`ultralytics_yolo` Flutter plugin):
   ```bash
   python -m ai.export_tflite --weights models/road_damage_yolo11n.pt
   ```
   This places `road_damage_yolo11n.tflite` into `flutter_app/android/app/src/main/assets/`.
