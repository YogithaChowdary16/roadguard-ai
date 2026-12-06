/// Runtime configuration for RoadGuard AI Flutter client.
class AppConfig {
  /// Override at build time using:
  /// flutter run --dart-define=API_BASE_URL=http://192.168.1.10:8000
  /// For Android Emulator talking to host localhost, 10.0.2.2:8000 is default.
  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000',
  );

  /// Name of the exported YOLO11 TFLite model inside android/app/src/main/assets/
  /// Used by the ultralytics_yolo plugin for on-device live camera inference.
  static const String onDeviceYoloModelAsset = 'road_damage_yolo11n';

  /// Minimum GPS distance (meters) before the mobile app auto-submits a new
  /// report for the same damage type during live scanning.
  static const double duplicateGuardRadiusMeters = 15.0;

  /// Cooldown between automatic reports for the same damage type during live scan.
  static const Duration autoReportCooldown = Duration(seconds: 20);
}
