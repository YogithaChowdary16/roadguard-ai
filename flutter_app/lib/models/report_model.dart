import 'detection_model.dart';

class DamageReportModel {
  final String id;
  final String userId;
  final String userName;
  final String userEmail;
  final String damageType;
  final double confidence;
  final String severity;
  final double severityScore;
  final double latitude;
  final double longitude;
  final String address;
  final String imageUrl;
  final String status;
  final String detectionSource;
  final List<DetectionBoxModel> detections;
  final String notes;
  final DateTime createdAt;
  final DateTime updatedAt;

  const DamageReportModel({
    required this.id,
    required this.userId,
    required this.userName,
    required this.userEmail,
    required this.damageType,
    required this.confidence,
    required this.severity,
    required this.severityScore,
    required this.latitude,
    required this.longitude,
    required this.address,
    required this.imageUrl,
    required this.status,
    required this.detectionSource,
    required this.detections,
    required this.notes,
    required this.createdAt,
    required this.updatedAt,
  });

  factory DamageReportModel.fromJson(Map<String, dynamic> json) {
    return DamageReportModel(
      id: json['id']?.toString() ?? '',
      userId: json['user_id']?.toString() ?? '',
      userName: json['user_name']?.toString() ?? 'Field Reporter',
      userEmail: json['user_email']?.toString() ?? '',
      damageType: json['damage_type']?.toString() ?? 'Road Damage',
      confidence: (json['confidence'] as num?)?.toDouble() ?? 0.0,
      severity: json['severity']?.toString() ?? 'Low',
      severityScore: (json['severity_score'] as num?)?.toDouble() ?? 0.0,
      latitude: (json['latitude'] as num?)?.toDouble() ?? 0.0,
      longitude: (json['longitude'] as num?)?.toDouble() ?? 0.0,
      address: json['address']?.toString() ?? '',
      imageUrl: json['image_url']?.toString() ?? '',
      status: json['status']?.toString() ?? 'Pending',
      detectionSource: json['detection_source']?.toString() ?? 'live_camera',
      detections: (json['detections'] as List<dynamic>? ?? const [])
          .map((e) => DetectionBoxModel.fromJson(e as Map<String, dynamic>))
          .toList(),
      notes: json['notes']?.toString() ?? '',
      createdAt: DateTime.tryParse(json['created_at']?.toString() ?? '') ??
          DateTime.now(),
      updatedAt: DateTime.tryParse(json['updated_at']?.toString() ?? '') ??
          DateTime.now(),
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'user_id': userId,
        'user_name': userName,
        'user_email': userEmail,
        'damage_type': damageType,
        'confidence': confidence,
        'severity': severity,
        'severity_score': severityScore,
        'latitude': latitude,
        'longitude': longitude,
        'address': address,
        'image_url': imageUrl,
        'status': status,
        'detection_source': detectionSource,
        'detections': detections.map((e) => e.toJson()).toList(),
        'notes': notes,
        'created_at': createdAt.toIso8601String(),
        'updated_at': updatedAt.toIso8601String(),
      };
}

class DashboardStatsModel {
  final int totalReports;
  final int pendingReports;
  final int inProgressReports;
  final int repairedReports;
  final int highSeverityReports;
  final int mediumSeverityReports;
  final int lowSeverityReports;
  final Map<String, int> byDamageType;

  const DashboardStatsModel({
    required this.totalReports,
    required this.pendingReports,
    required this.inProgressReports,
    required this.repairedReports,
    required this.highSeverityReports,
    required this.mediumSeverityReports,
    required this.lowSeverityReports,
    required this.byDamageType,
  });

  factory DashboardStatsModel.fromJson(Map<String, dynamic> json) {
    final rawMap = json['by_damage_type'] as Map<String, dynamic>? ?? const {};
    return DashboardStatsModel(
      totalReports: (json['total_reports'] as num?)?.toInt() ?? 0,
      pendingReports: (json['pending_reports'] as num?)?.toInt() ?? 0,
      inProgressReports: (json['in_progress_reports'] as num?)?.toInt() ?? 0,
      repairedReports: (json['repaired_reports'] as num?)?.toInt() ?? 0,
      highSeverityReports: (json['high_severity_reports'] as num?)?.toInt() ?? 0,
      mediumSeverityReports:
          (json['medium_severity_reports'] as num?)?.toInt() ?? 0,
      lowSeverityReports: (json['low_severity_reports'] as num?)?.toInt() ?? 0,
      byDamageType: rawMap.map((k, v) => MapEntry(k, (v as num).toInt())),
    );
  }
}
