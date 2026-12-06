import 'dart:typed_data';

class DetectionBoxModel {
  final int classId;
  final String rawClassName;
  final String damageType;
  final double confidence;
  final List<double> bboxXyxy;
  final List<double> normalizedXyxy;
  final double areaRatio;
  final String severity;
  final double severityScore;

  const DetectionBoxModel({
    required this.classId,
    required this.rawClassName,
    required this.damageType,
    required this.confidence,
    required this.bboxXyxy,
    required this.normalizedXyxy,
    required this.areaRatio,
    required this.severity,
    required this.severityScore,
  });

  factory DetectionBoxModel.fromJson(Map<String, dynamic> json) {
    return DetectionBoxModel(
      classId: (json['class_id'] as num?)?.toInt() ?? 0,
      rawClassName: json['raw_class_name']?.toString() ?? '',
      damageType: json['damage_type']?.toString() ?? 'Damaged Road Surface',
      confidence: (json['confidence'] as num?)?.toDouble() ?? 0.0,
      bboxXyxy: (json['bbox_xyxy'] as List<dynamic>? ?? const [])
          .map((e) => (e as num).toDouble())
          .toList(),
      normalizedXyxy: (json['normalized_xyxy'] as List<dynamic>? ?? const [])
          .map((e) => (e as num).toDouble())
          .toList(),
      areaRatio: (json['area_ratio'] as num?)?.toDouble() ?? 0.0,
      severity: json['severity']?.toString() ?? 'Low',
      severityScore: (json['severity_score'] as num?)?.toDouble() ?? 0.0,
    );
  }

  Map<String, dynamic> toJson() => {
        'class_id': classId,
        'raw_class_name': rawClassName,
        'damage_type': damageType,
        'confidence': confidence,
        'bbox_xyxy': bboxXyxy,
        'normalized_xyxy': normalizedXyxy,
        'area_ratio': areaRatio,
        'severity': severity,
        'severity_score': severityScore,
      };
}

class DetectionResponseModel {
  final bool roadDetected;
  final String statusMessage;
  final bool damageDetected;
  final int detectionCount;
  final String? primaryDamageType;
  final String overallSeverity;
  final double overallSeverityScore;
  final int imageWidth;
  final int imageHeight;
  final double inferenceMs;
  final String modelName;
  final List<DetectionBoxModel> detections;
  final String? annotatedImageBase64;
  final bool reportCreated;
  final bool isDuplicate;
  final String? duplicateOfReportId;
  final Map<String, dynamic>? reportJson;
  final Uint8List? localCapturedBytes;

  const DetectionResponseModel({
    this.roadDetected = true,
    this.statusMessage = 'Road surface verified.',
    required this.damageDetected,
    required this.detectionCount,
    required this.primaryDamageType,
    required this.overallSeverity,
    required this.overallSeverityScore,
    required this.imageWidth,
    required this.imageHeight,
    required this.inferenceMs,
    required this.modelName,
    required this.detections,
    this.annotatedImageBase64,
    this.reportCreated = false,
    this.isDuplicate = false,
    this.duplicateOfReportId,
    this.reportJson,
    this.localCapturedBytes,
  });

  factory DetectionResponseModel.fromJson(
    Map<String, dynamic> json, {
    Uint8List? localCapturedBytes,
  }) {
    return DetectionResponseModel(
      roadDetected: json['road_detected'] != false,
      statusMessage:
          json['status_message']?.toString() ?? 'Road surface verified.',
      damageDetected: json['damage_detected'] == true,
      detectionCount: (json['detection_count'] as num?)?.toInt() ?? 0,
      primaryDamageType: json['primary_damage_type']?.toString(),
      overallSeverity: json['overall_severity']?.toString() ?? 'Low',
      overallSeverityScore:
          (json['overall_severity_score'] as num?)?.toDouble() ?? 0.0,
      imageWidth: (json['image_width'] as num?)?.toInt() ?? 0,
      imageHeight: (json['image_height'] as num?)?.toInt() ?? 0,
      inferenceMs: (json['inference_ms'] as num?)?.toDouble() ?? 0.0,
      modelName: json['model_name']?.toString() ?? 'YOLO11',
      detections: (json['detections'] as List<dynamic>? ?? const [])
          .map((e) => DetectionBoxModel.fromJson(e as Map<String, dynamic>))
          .toList(),
      annotatedImageBase64: json['annotated_image_base64']?.toString(),
      reportCreated: json['report_created'] == true,
      isDuplicate: json['is_duplicate'] == true,
      duplicateOfReportId: json['duplicate_of_report_id']?.toString(),
      reportJson: json['report'] as Map<String, dynamic>?,
      localCapturedBytes: localCapturedBytes,
    );
  }
}
