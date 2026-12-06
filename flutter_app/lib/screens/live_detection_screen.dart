import 'dart:async';
import 'dart:typed_data';

import 'package:camera/camera.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart' show rootBundle;
import 'package:permission_handler/permission_handler.dart';
import 'package:provider/provider.dart';
import 'package:ultralytics_yolo/ultralytics_yolo.dart';

import '../config/app_config.dart';
import '../config/theme.dart';
import '../models/detection_model.dart';
import '../services/auth_service.dart';
import '../services/detection_api_service.dart';
import '../services/firestore_service.dart';
import '../services/location_service.dart';
import '../widgets/bounding_box_painter.dart';
import '../widgets/severity_badge.dart';
import 'detection_results_screen.dart';

enum LiveEngineMode { onDeviceYolo, backendYoloStream }

class LiveDetectionScreen extends StatefulWidget {
  const LiveDetectionScreen({super.key});

  @override
  State<LiveDetectionScreen> createState() => _LiveDetectionScreenState();
}

class _LiveDetectionScreenState extends State<LiveDetectionScreen> {
  final _apiService = DetectionApiService();
  final _firestoreService = FirestoreService();
  final _locationService = LocationService();
  final YOLOViewController _yoloController = YOLOViewController();

  CameraController? _cameraController;
  CameraLensDirection _lensDirection = CameraLensDirection.back;
  bool _torchEnabled = false;
  LiveEngineMode _engineMode = LiveEngineMode.backendYoloStream;
  bool _hasLocalTfliteAsset = false;

  bool _permissionsGranted = false;
  bool _initializing = true;
  bool _isScanning = false;
  bool _isFrameBusy = false;
  bool _autoReportEnabled = true;
  double _confidenceThreshold = 0.35;
  String? _errorBanner;
  String? _reportToast;

  CapturedLocation? _currentLocation;
  List<DetectionBoxModel> _liveBoxes = const [];
  DetectionResponseModel? _lastResponse;
  bool _roadDetected = true;
  String _statusMessage = '';
  String _overallSeverity = 'Low';
  double _overallSeverityScore = 0.0;

  // Client-side duplicate suppression cache while driving/walking
  final Map<String, ({double lat, double lon, DateTime time})> _recentReported =
      {};

  Timer? _gpsRefreshTimer;

  @override
  void initState() {
    super.initState();
    _bootstrap();
  }

  @override
  void dispose() {
    _isScanning = false;
    _gpsRefreshTimer?.cancel();
    _cameraController?.dispose();
    super.dispose();
  }

  Future<void> _bootstrap() async {
    setState(() {
      _initializing = true;
      _errorBanner = null;
    });

    final camStatus = await Permission.camera.request();
    final locStatus = await Permission.locationWhenInUse.request();

    if (!camStatus.isGranted || !locStatus.isGranted) {
      if (!mounted) return;
      setState(() {
        _permissionsGranted = false;
        _initializing = false;
        _errorBanner =
            'Camera and GPS permissions are required for live road damage scanning.';
      });
      return;
    }

    _hasLocalTfliteAsset = await _checkLocalTfliteAsset();
    _engineMode = _hasLocalTfliteAsset
        ? LiveEngineMode.onDeviceYolo
        : LiveEngineMode.backendYoloStream;

    await _refreshLocation();
    _gpsRefreshTimer?.cancel();
    _gpsRefreshTimer = Timer.periodic(
      const Duration(seconds: 6),
      (_) => _refreshLocation(),
    );

    if (_engineMode == LiveEngineMode.backendYoloStream) {
      await _initCameraController();
    }

    if (!mounted) return;
    setState(() {
      _permissionsGranted = true;
      _initializing = false;
    });
  }

  Future<bool> _checkLocalTfliteAsset() async {
    try {
      await rootBundle.load(
        'android/app/src/main/assets/${AppConfig.onDeviceYoloModelAsset}.tflite',
      );
      return true;
    } catch (_) {
      return false;
    }
  }

  Future<void> _initCameraController() async {
    try {
      final cameras = await availableCameras();
      if (cameras.isEmpty) {
        setState(() => _errorBanner = 'No device camera found.');
        return;
      }
      final selectedCam = cameras.firstWhere(
        (c) => c.lensDirection == _lensDirection,
        orElse: () => cameras.first,
      );
      final controller = CameraController(
        selectedCam,
        ResolutionPreset.medium,
        enableAudio: false,
        imageFormatGroup: ImageFormatGroup.jpeg,
      );
      await controller.initialize();
      if (_torchEnabled && _lensDirection == CameraLensDirection.back) {
        try {
          await controller.setFlashMode(FlashMode.torch);
        } catch (_) {
          _torchEnabled = false;
        }
      }
      await _cameraController?.dispose();
      _cameraController = controller;
    } catch (e) {
      if (!mounted) return;
      setState(() => _errorBanner = 'Camera initialization failed: $e');
    }
  }

  Future<void> _toggleTorch() async {
    if (_engineMode != LiveEngineMode.backendYoloStream) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Switch to Camera Stream -> FastAPI YOLO11 mode to toggle the night torch.',
          ),
        ),
      );
      return;
    }
    final controller = _cameraController;
    if (controller == null || !controller.value.isInitialized) return;

    final nextState = !_torchEnabled;
    try {
      await controller.setFlashMode(nextState ? FlashMode.torch : FlashMode.off);
      if (mounted) {
        setState(() => _torchEnabled = nextState);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Torch not available on this camera: $e')),
        );
      }
    }
  }

  Future<void> _switchCamera() async {
    if (_engineMode != LiveEngineMode.backendYoloStream) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Camera switching is available in Camera Stream -> FastAPI YOLO11 mode.',
          ),
        ),
      );
      return;
    }
    setState(() {
      _lensDirection = _lensDirection == CameraLensDirection.back
          ? CameraLensDirection.front
          : CameraLensDirection.back;
      if (_lensDirection == CameraLensDirection.front) {
        _torchEnabled = false;
      }
    });
    await _initCameraController();
    if (mounted) setState(() {});
  }

  Future<void> _refreshLocation() async {
    try {
      final loc = await _locationService.getCurrentLocation(
        resolveAddress: false,
      );
      if (mounted) {
        setState(() => _currentLocation = loc);
      }
    } catch (e) {
      if (mounted) {
        setState(() => _errorBanner = e.toString().replaceFirst('Exception: ', ''));
      }
    }
  }

  Future<void> _startScanning() async {
    if (!_permissionsGranted) {
      await _bootstrap();
      return;
    }

    if (_engineMode == LiveEngineMode.backendYoloStream &&
        (_cameraController == null ||
            !_cameraController!.value.isInitialized)) {
      await _initCameraController();
    }

    setState(() {
      _isScanning = true;
      _errorBanner = null;
    });

    if (_engineMode == LiveEngineMode.backendYoloStream) {
      _runBackendCameraLoop();
    } else {
      await _yoloController.setConfidenceThreshold(_confidenceThreshold);
      await _yoloController.setShowOverlays(true);
    }
  }

  Future<void> _stopScanning() async {
    setState(() {
      _isScanning = false;
    });
    if (_engineMode == LiveEngineMode.onDeviceYolo) {
      await _yoloController.setShowOverlays(false);
    }
  }

  Future<void> _switchEngine(LiveEngineMode mode) async {
    if (mode == LiveEngineMode.onDeviceYolo && !_hasLocalTfliteAsset) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Export road_damage_yolo11n.tflite to android/app/src/main/assets/ to enable on-device mode.',
          ),
        ),
      );
      return;
    }

    final wasScanning = _isScanning;
    await _stopScanning();

    if (mode == LiveEngineMode.backendYoloStream) {
      await _initCameraController();
    } else {
      await _cameraController?.dispose();
      _cameraController = null;
    }

    setState(() {
      _engineMode = mode;
      _liveBoxes = const [];
    });

    if (wasScanning) {
      await _startScanning();
    }
  }

  Future<void> _runBackendCameraLoop() async {
    while (mounted &&
        _isScanning &&
        _engineMode == LiveEngineMode.backendYoloStream) {
      final controller = _cameraController;
      if (controller == null || !controller.value.isInitialized) {
        await Future.delayed(const Duration(milliseconds: 300));
        continue;
      }
      if (_isFrameBusy) {
        await Future.delayed(const Duration(milliseconds: 100));
        continue;
      }

      _isFrameBusy = true;
      try {
        final xFile = await controller.takePicture();
        final bytes = await xFile.readAsBytes();
        final loc = _currentLocation;
        final user = context.read<AuthService>().currentUser;

        final canAutoReport = _autoReportEnabled && loc != null;
        final res = await _apiService.detectImageBytes(
          imageBytes: bytes,
          filename: 'live_frame.jpg',
          isLiveFrame: true,
          autoReport: false,
          confidence: _confidenceThreshold,
          latitude: loc?.latitude,
          longitude: loc?.longitude,
          userId: user?.uid ?? 'anonymous',
          userName: user?.name ?? 'Field Reporter',
          userEmail: user?.email ?? '',
          includeAnnotatedImage: false,
        );

        if (!mounted || !_isScanning) break;
        setState(() {
          _liveBoxes = res.detections;
          _lastResponse = res;
          _roadDetected = res.roadDetected;
          _statusMessage = res.statusMessage;
          _overallSeverity = res.overallSeverity;
          _overallSeverityScore = res.overallSeverityScore;
          _errorBanner = null;
        });

        if (canAutoReport && res.damageDetected) {
          await _maybeAutoSubmitReport(
            detections: res.detections,
            primaryDamageType: res.primaryDamageType ?? 'Road Damage',
            severity: res.overallSeverity,
            severityScore: res.overallSeverityScore,
            capturedBytes: bytes,
            location: loc,
          );
        }
      } catch (e) {
        if (mounted) {
          setState(() => _errorBanner = e.toString());
        }
      } finally {
        _isFrameBusy = false;
      }

      await Future.delayed(const Duration(milliseconds: 450));
    }
  }

  Future<void> _onDeviceYoloResults(List<YOLOResult> results) async {
    if (!mounted || !_isScanning) return;

    final converted = results.map((r) {
      final norm = r.normalizedBox;
      final areaRatio = (norm.width * norm.height).clamp(0.0, 1.0);
      final label = _prettyClassName(r.className);
      final sev = _estimateSeverity(label, areaRatio, r.confidence);
      return DetectionBoxModel(
        classId: r.classIndex,
        rawClassName: r.className,
        damageType: label,
        confidence: r.confidence,
        bboxXyxy: [
          r.boundingBox.left,
          r.boundingBox.top,
          r.boundingBox.right,
          r.boundingBox.bottom,
        ],
        normalizedXyxy: [norm.left, norm.top, norm.right, norm.bottom],
        areaRatio: areaRatio,
        severity: sev.$1,
        severityScore: sev.$2,
      );
    }).toList();

    var overallSev = 'Low';
    var bestScore = 0.0;
    String? primaryType;
    for (final box in converted) {
      if (box.severityScore >= bestScore) {
        bestScore = box.severityScore;
        overallSev = box.severity;
        primaryType = box.damageType;
      }
    }

    setState(() {
      _liveBoxes = converted;
      _overallSeverity = overallSev;
      _overallSeverityScore = bestScore;
    });

    if (_autoReportEnabled &&
        converted.isNotEmpty &&
        _currentLocation != null &&
        !_isFrameBusy) {
      final loc = _currentLocation!;
      if (_shouldSkipClientDuplicate(primaryType ?? 'Road Damage', loc)) {
        return;
      }
      _isFrameBusy = true;
      try {
        final frameBytes = await _yoloController.captureFrame();
        if (frameBytes != null) {
          await _maybeAutoSubmitReport(
            detections: converted,
            primaryDamageType: primaryType ?? 'Road Damage',
            severity: overallSev,
            severityScore: bestScore,
            capturedBytes: frameBytes,
            location: loc,
          );
        }
      } finally {
        _isFrameBusy = false;
      }
    }
  }

  bool _shouldSkipClientDuplicate(String damageType, CapturedLocation loc) {
    final key = damageType.toLowerCase();
    final prev = _recentReported[key];
    if (prev == null) return false;
    final elapsed = DateTime.now().difference(prev.time);
    final dist = _locationService.distanceMeters(
      prev.lat,
      prev.lon,
      loc.latitude,
      loc.longitude,
    );
    return elapsed < AppConfig.autoReportCooldown &&
        dist < AppConfig.duplicateGuardRadiusMeters;
  }

  Future<void> _maybeAutoSubmitReport({
    required List<DetectionBoxModel> detections,
    required String primaryDamageType,
    required String severity,
    required double severityScore,
    required Uint8List capturedBytes,
    required CapturedLocation location,
  }) async {
    if (_shouldSkipClientDuplicate(primaryDamageType, location)) return;
    _recentReported[primaryDamageType.toLowerCase()] = (
      lat: location.latitude,
      lon: location.longitude,
      time: DateTime.now(),
    );

    try {
      final user = context.read<AuthService>().currentUser;
      final address = await _locationService.reverseGeocode(
        location.latitude,
        location.longitude,
      );
      final best = detections.reduce(
        (a, b) => a.severityScore >= b.severityScore ? a : b,
      );

      final outcome = await _firestoreService.createReport(
        userId: user?.uid ?? 'anonymous',
        userName: user?.name ?? 'Field Reporter',
        userEmail: user?.email ?? '',
        damageType: primaryDamageType,
        confidence: best.confidence,
        severity: severity,
        severityScore: severityScore,
        latitude: location.latitude,
        longitude: location.longitude,
        address: address,
        detectionSource: 'live_camera',
        detections: detections,
        imageBytes: capturedBytes,
      );

      if (!mounted) return;
      final created = outcome['created'] == true;
      setState(() {
        _reportToast = created
            ? 'Auto-reported $primaryDamageType ($severity)'
            : 'Duplicate suppressed near current GPS';
      });
    } catch (e) {
      if (mounted) {
        setState(() => _reportToast = 'Auto-report failed: $e');
      }
    }
  }

  String _prettyClassName(String raw) {
    switch (raw.toLowerCase().trim()) {
      case 'd00':
      case 'longitudinal_crack':
        return 'Longitudinal Crack';
      case 'd10':
      case 'transverse_crack':
        return 'Transverse Crack';
      case 'd20':
      case 'alligator_crack':
        return 'Alligator Crack';
      case 'd40':
      case 'pothole':
        return 'Pothole';
      default:
        return raw.replaceAll('_', ' ');
    }
  }

  (String, double) _estimateSeverity(
      String type, double areaRatio, double conf) {
    final lower = type.toLowerCase();
    final weight = lower.contains('pothole')
        ? 1.0
        : lower.contains('alligator')
            ? 0.85
            : 0.55;
    final scaledArea = (areaRatio / 0.08).clamp(0.0, 1.0);
    final score = (0.45 * weight) + (0.40 * scaledArea) + (0.15 * conf);
    if (score >= 0.72) return ('High', score);
    if (score >= 0.45) return ('Medium', score);
    return ('Low', score);
  }

  void _openLatestDetails() {
    final res = _lastResponse ??
        DetectionResponseModel(
          damageDetected: _liveBoxes.isNotEmpty,
          detectionCount: _liveBoxes.length,
          primaryDamageType:
              _liveBoxes.isNotEmpty ? _liveBoxes.first.damageType : null,
          overallSeverity: _overallSeverity,
          overallSeverityScore: _overallSeverityScore,
          imageWidth: 640,
          imageHeight: 480,
          inferenceMs: 0,
          modelName: _engineMode == LiveEngineMode.onDeviceYolo
              ? 'YOLO11 On-Device'
              : 'YOLO11 FastAPI',
          detections: _liveBoxes,
        );

    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => DetectionResultsScreen(
          result: res,
          latitude: _currentLocation?.latitude,
          longitude: _currentLocation?.longitude,
          address: _currentLocation?.address ?? '',
          detectionSource: 'live_camera',
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppTheme.darkBlue,
      appBar: AppBar(
        title: const Text('Live Road Detection'),
        actions: [
          IconButton(
            tooltip: _torchEnabled ? 'Turn Torch Off' : 'Turn Torch On',
            icon: Icon(
              _torchEnabled
                  ? Icons.flashlight_on_rounded
                  : Icons.flashlight_off_rounded,
              color: _torchEnabled ? AppTheme.severityMedium : null,
            ),
            onPressed: _toggleTorch,
          ),
          IconButton(
            tooltip: 'Switch Front / Back Camera',
            icon: const Icon(Icons.cameraswitch_rounded),
            onPressed: _switchCamera,
          ),
          PopupMenuButton<LiveEngineMode>(
            icon: const Icon(Icons.tune_rounded),
            onSelected: _switchEngine,
            itemBuilder: (_) => [
              PopupMenuItem(
                value: LiveEngineMode.onDeviceYolo,
                child: Text(
                  'On-Device YOLO11 (${_hasLocalTfliteAsset ? 'Ready' : 'Needs .tflite'})',
                ),
              ),
              const PopupMenuItem(
                value: LiveEngineMode.backendYoloStream,
                child: Text('Camera Stream → FastAPI YOLO11'),
              ),
            ],
          ),
        ],
      ),
      body: _initializing
          ? const Center(
              child: CircularProgressIndicator(color: AppTheme.lightBlue),
            )
          : !_permissionsGranted
              ? _PermissionDeniedView(
                  message: _errorBanner ?? 'Camera & GPS permissions needed.',
                  onRetry: _bootstrap,
                  onOpenSettings: openAppSettings,
                )
              : Column(
                  children: [
                    // Live Camera Viewport
                    Expanded(
                      child: Stack(
                        fit: StackFit.expand,
                        children: [
                          _buildCameraViewport(),
                          // Top GPS & Engine Status Pill
                          Positioned(
                            top: 12,
                            left: 12,
                            right: 12,
                            child: Row(
                              children: [
                                Expanded(
                                  child: Container(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 12,
                                      vertical: 8,
                                    ),
                                    decoration: BoxDecoration(
                                      color: AppTheme.darkBlue
                                          .withValues(alpha: 0.82),
                                      borderRadius: BorderRadius.circular(12),
                                      border: Border.all(
                                        color: AppTheme.lightBlue
                                            .withValues(alpha: 0.4),
                                      ),
                                    ),
                                    child: Row(
                                      children: [
                                        Icon(
                                          Icons.gps_fixed_rounded,
                                          size: 16,
                                          color: _currentLocation != null
                                              ? AppTheme.lightBlue
                                              : AppTheme.severityMedium,
                                        ),
                                        const SizedBox(width: 6),
                                        Expanded(
                                          child: Text(
                                            _currentLocation != null
                                                ? '${_currentLocation!.latitude.toStringAsFixed(5)}, ${_currentLocation!.longitude.toStringAsFixed(5)}'
                                                : 'Acquiring GPS fix...',
                                            style: const TextStyle(
                                              color: AppTheme.pureWhite,
                                              fontSize: 12,
                                              fontWeight: FontWeight.w600,
                                            ),
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 8),
                                Container(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 10,
                                    vertical: 8,
                                  ),
                                  decoration: BoxDecoration(
                                    color: _isScanning
                                        ? AppTheme.statusRepaired
                                        : AppTheme.navySurface,
                                    borderRadius: BorderRadius.circular(12),
                                  ),
                                  child: Text(
                                    _isScanning ? 'SCANNING' : 'PAUSED',
                                    style: const TextStyle(
                                      color: AppTheme.pureWhite,
                                      fontSize: 11,
                                      fontWeight: FontWeight.w800,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                          if (_errorBanner != null)
                            Positioned(
                              top: 62,
                              left: 12,
                              right: 12,
                              child: Container(
                                padding: const EdgeInsets.all(10),
                                decoration: BoxDecoration(
                                  color: AppTheme.severityHigh
                                      .withValues(alpha: 0.9),
                                  borderRadius: BorderRadius.circular(10),
                                ),
                                child: Text(
                                  _errorBanner!,
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontSize: 12,
                                  ),
                                ),
                              ),
                            ),
                          if (_reportToast != null)
                            Positioned(
                              bottom: 14,
                              left: 14,
                              right: 14,
                              child: Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 14,
                                  vertical: 10,
                                ),
                                decoration: BoxDecoration(
                                  color: AppTheme.darkBlue
                                      .withValues(alpha: 0.9),
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(color: AppTheme.lightBlue),
                                ),
                                child: Text(
                                  _reportToast!,
                                  style: const TextStyle(
                                    color: AppTheme.softSky,
                                    fontSize: 12.5,
                                    fontWeight: FontWeight.w700,
                                  ),
                                  textAlign: TextAlign.center,
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),

                    // Bottom Control & Detection Telemetry Sheet
                    Container(
                      padding: const EdgeInsets.all(16),
                      decoration: const BoxDecoration(
                        color: AppTheme.pureWhite,
                        borderRadius:
                            BorderRadius.vertical(top: Radius.circular(24)),
                      ),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  !_roadDetected
                                      ? (_statusMessage.isNotEmpty
                                          ? _statusMessage
                                          : 'Road Not Found')
                                      : _liveBoxes.isEmpty
                                          ? 'No damage in current frame'
                                          : '${_liveBoxes.length} Damage(s): ${_liveBoxes.first.damageType} (${(_liveBoxes.first.confidence * 100).toStringAsFixed(1)}%)',
                                  style: TextStyle(
                                    color: !_roadDetected
                                        ? AppTheme.severityHigh
                                        : AppTheme.darkBlue,
                                    fontWeight: FontWeight.w800,
                                    fontSize: 14.5,
                                  ),
                                ),
                              ),
                              if (_liveBoxes.isNotEmpty)
                                SeverityBadge(
                                  severity: _overallSeverity,
                                  compact: true,
                                ),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              Expanded(
                                child: SwitchListTile(
                                  contentPadding: EdgeInsets.zero,
                                  dense: true,
                                  title: const Text(
                                    'Auto-Report Detected Damage',
                                    style: TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w700,
                                      color: AppTheme.darkBlue,
                                    ),
                                  ),
                                  value: _autoReportEnabled,
                                  onChanged: (v) =>
                                      setState(() => _autoReportEnabled = v),
                                ),
                              ),
                              if (_liveBoxes.isNotEmpty)
                                TextButton(
                                  onPressed: _openLatestDetails,
                                  child: const Text('Inspect'),
                                ),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              Expanded(
                                child: ElevatedButton.icon(
                                  style: ElevatedButton.styleFrom(
                                    backgroundColor: _isScanning
                                        ? AppTheme.severityHigh
                                        : AppTheme.darkBlue,
                                  ),
                                  onPressed: _isScanning
                                      ? _stopScanning
                                      : _startScanning,
                                  icon: Icon(
                                    _isScanning
                                        ? Icons.stop_circle_rounded
                                        : Icons.play_circle_fill_rounded,
                                  ),
                                  label: Text(
                                    _isScanning
                                        ? 'Stop Camera'
                                        : 'Start Camera',
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
    );
  }

  Widget _buildCameraViewport() {
    if (_engineMode == LiveEngineMode.onDeviceYolo) {
      if (!_isScanning) {
        return const Center(
          child: Text(
            'Press "Start Camera" to begin live YOLO11 road scanning.',
            style: TextStyle(color: AppTheme.softSky),
          ),
        );
      }
      return YOLOView(
        modelPath: AppConfig.onDeviceYoloModelAsset,
        task: YOLOTask.detect,
        controller: _yoloController,
        onResult: _onDeviceYoloResults,
      );
    }

    final controller = _cameraController;
    if (controller == null || !controller.value.isInitialized) {
      return const Center(
        child: Text(
          'Initializing mobile camera...',
          style: TextStyle(color: AppTheme.softSky),
        ),
      );
    }

    return Stack(
      fit: StackFit.expand,
      children: [
        CameraPreview(controller),
        if (_liveBoxes.isNotEmpty)
          CustomPaint(
            painter: BoundingBoxPainter(detections: _liveBoxes),
          ),
      ],
    );
  }
}

class _PermissionDeniedView extends StatelessWidget {
  final String message;
  final VoidCallback onRetry;
  final Future<bool> Function() onOpenSettings;

  const _PermissionDeniedView({
    required this.message,
    required this.onRetry,
    required this.onOpenSettings,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(
            Icons.videocam_off_rounded,
            color: AppTheme.lightBlue,
            size: 64,
          ),
          const SizedBox(height: 16),
          Text(
            message,
            textAlign: TextAlign.center,
            style: const TextStyle(color: AppTheme.pureWhite, fontSize: 15),
          ),
          const SizedBox(height: 20),
          ElevatedButton(
            style: ElevatedButton.styleFrom(
              backgroundColor: AppTheme.lightBlue,
              foregroundColor: AppTheme.darkBlue,
            ),
            onPressed: onRetry,
            child: const Text('Grant Permissions'),
          ),
          const SizedBox(height: 10),
          TextButton(
            onPressed: onOpenSettings,
            child: const Text(
              'Open App Settings',
              style: TextStyle(color: AppTheme.softSky),
            ),
          ),
        ],
      ),
    );
  }
}
