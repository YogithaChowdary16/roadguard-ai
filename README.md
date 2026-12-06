# RoadGuard AI — Road Damage Detection & Reporting System

An end-to-end **AI-Based Road Damage Detection and Reporting System** built with **Flutter (Android)**, **YOLO11 (`ultralytics` + `ultralytics_yolo`)**, **FastAPI**, **Firebase Firestore & Storage**, **Geolocator**, and **Google Maps**.

---

## Key Features

1. **User Registration & Login (`WelcomeScreen`, `LoginRegisterScreen`, `HomeDashboardScreen`)**
   - Supports Citizen/Driver and Road Authority Admin roles.
   - Integrates with Firebase Auth + Firestore `users` collection, with automatic FastAPI backend profile synchronization.
2. **Real-Time Live Road Damage Detection (`LiveDetectionScreen`)**
   - Uses **Ultralytics YOLO11** with two live camera engines:
     - **On-device YOLO11 (`ultralytics_yolo` `YOLOView`)** using an exported `.tflite` model in `flutter_app/android/app/src/main/assets/`.
     - **Live Camera Stream (`camera` `CameraController`) → FastAPI YOLO11 (`/api/v1/detect/frame`)** when streaming to the Python server.
   - Real-time bounding boxes, damage category labels (`Pothole`, `Longitudinal Crack`, `Transverse Crack`, `Alligator Crack`, `Damaged Road Surface`), confidence percentages, and **Start Camera / Stop Camera** controls.
3. **Image-Based Detection (`ImageUploadScreen`, `DetectionResultsScreen`)**
   - Upload photos from gallery or capture on the spot and inspect bounding boxes, severity score, and confidence.
4. **Automatic GPS Location & Google Maps (`LocationService`, `GpsMapScreen`)**
   - Captures latitude, longitude, and reverse-geocoded street address via `geolocator` & `geocoding`.
   - Displays color-coded damage markers on `google_maps_flutter`.
5. **Automatic Reporting & Duplicate Prevention (`backend/ai/deduplication.py`)**
   - Automatically saves damage image, damage type, GPS coordinates, severity, and timestamp.
   - Prevents duplicate active reports within **15 meters** using Haversine distance and a configurable cooldown window.
6. **Damage Severity Classification (`backend/ai/severity.py`)**
   - Classifies detections as **Low**, **Medium**, or **High** based on damage structural weight, bounding-box area ratio, confidence score, and damage cluster density.
7. **My Reports & Admin Dashboard (`MyReportsScreen`, `AdminDashboardScreen`)**
   - Users track their submitted damage images, locations, and status.
   - Admins view totals (Total Detected, Pending, In Progress, Repaired), an interactive damage map, and update status (`Pending` → `In Progress` → `Repaired`).

---

## Project Structure

```text
road/
├── backend/
│   ├── ai/
│   │   ├── data.yaml                # YOLO11 dataset definition (RDD2022 classes)
│   │   ├── deduplication.py         # Haversine GPS & time-window duplicate check
│   │   ├── detector.py              # YOLO11 inference & severity integration
│   │   ├── export_tflite.py         # Export trained .pt -> Android .tflite asset
│   │   ├── severity.py              # Low / Medium / High severity classifier
│   │   └── train_road_damage.py     # YOLO11 fine-tuning script
│   ├── app/
│   │   ├── config.py
│   │   ├── firebase_service.py      # Firestore + Firebase Storage + local fallback
│   │   ├── main.py                  # FastAPI entry point
│   │   ├── schemas.py
│   │   └── routes/
│   │       ├── auth.py
│   │       ├── detection.py
│   │       └── reports.py
│   ├── models/
│   │   └── README.md                # Model placement guide
│   ├── tests/
│   │   ├── test_api.py
│   │   └── test_severity_and_dedup.py
│   ├── .env.example
│   └── requirements.txt
├── firebase/
│   ├── firestore.indexes.json
│   ├── firestore.rules
│   └── storage.rules
└── flutter_app/
    ├── android/
    ├── lib/
    │   ├── config/
    │   ├── models/
    │   ├── screens/
    │   ├── services/
    │   ├── widgets/
    │   └── main.dart
    └── pubspec.yaml
```

---

## Setup & Installation

### 1. Python FastAPI + YOLO11 Backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

#### Add or Train the YOLO11 Road Damage Model
This project **does not fake detections**. Place your trained road damage weights at `backend/models/road_damage_yolo11n.pt`, or train one using RDD2022 / Roboflow YOLO dataset:

```bash
cd backend
python -m ai.train_road_damage --data ai/data.yaml --model yolo11n.pt --epochs 80
python -m ai.export_tflite --weights models/road_damage_yolo11n.pt
```

The second command automatically copies `road_damage_yolo11n.tflite` into `flutter_app/android/app/src/main/assets/` for on-device Android detection via `ultralytics_yolo`.

#### Start the Backend Server

```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Verify health at `http://localhost:8000/health` and interactive API docs at `http://localhost:8000/docs`.

#### Run Backend Tests

```bash
cd backend
pytest
```

---

### 2. Firebase Configuration

1. Create a Firebase project and enable **Authentication (Email/Password)**, **Cloud Firestore**, and **Firebase Storage**.
2. Deploy security rules from `firebase/firestore.rules`, `firebase/firestore.indexes.json`, and `firebase/storage.rules`.
3. Download your Firebase service account JSON key and set in `backend/.env`:
   ```env
   FIREBASE_CREDENTIALS_PATH=/path/to/serviceAccountKey.json
   FIREBASE_STORAGE_BUCKET=your-project.appspot.com
   ```
4. For the Android app:
   - Place `google-services.json` inside `flutter_app/android/app/`.
   - Uncomment `id("com.google.gms.google-services")` in `flutter_app/android/app/build.gradle.kts`.
   - Run `flutterfire configure` (or pass `--dart-define=FIREBASE_API_KEY=...` etc.).

---

### 3. Google Maps & Flutter Android App

1. Add your Google Maps Android SDK API key in `flutter_app/android/gradle.properties`:
   ```properties
   MAPS_API_KEY=YOUR_ACTUAL_GOOGLE_MAPS_API_KEY
   ```
2. Install Flutter dependencies and run on an Android device/emulator:
   ```bash
   cd flutter_app
   flutter pub get
   flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
   ```
   > On a physical Android phone over Wi-Fi, replace `10.0.2.2` with your PC's LAN IP (e.g., `http://192.168.1.25:8000`).
