import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import '../config/app_config.dart';
import '../models/detection_model.dart';
import '../models/report_model.dart';

class DetectionApiException implements Exception {
  final int statusCode;
  final String message;

  DetectionApiException(this.statusCode, this.message);

  @override
  String toString() => message;
}

class DetectionApiService {
  final String baseUrl;
  final http.Client _client;

  DetectionApiService({
    String? baseUrl,
    http.Client? client,
  })  : baseUrl = baseUrl ?? AppConfig.apiBaseUrl,
        _client = client ?? http.Client();

  Future<Map<String, dynamic>> getModelStatus() async {
    final uri = Uri.parse('$baseUrl/api/v1/model/status');
    final res = await _client.get(uri).timeout(const Duration(seconds: 6));
    if (res.statusCode != 200) {
      throw DetectionApiException(res.statusCode, _extractError(res.body));
    }
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<DetectionResponseModel> detectImageBytes({
    required Uint8List imageBytes,
    required String filename,
    bool isLiveFrame = false,
    bool autoReport = false,
    double? confidence,
    double? latitude,
    double? longitude,
    String? userId,
    String userName = 'Field Reporter',
    String userEmail = '',
    String address = '',
    bool includeAnnotatedImage = true,
  }) async {
    final endpoint =
        isLiveFrame ? '/api/v1/detect/frame' : '/api/v1/detect/image';
    final uri = Uri.parse('$baseUrl$endpoint');

    final request = http.MultipartRequest('POST', uri)
      ..files.add(
        http.MultipartFile.fromBytes(
          'file',
          imageBytes,
          filename: filename,
        ),
      )
      ..fields['auto_report'] = autoReport.toString()
      ..fields['include_annotated_image'] = includeAnnotatedImage.toString()
      ..fields['user_name'] = userName
      ..fields['user_email'] = userEmail
      ..fields['address'] = address;

    if (confidence != null) {
      request.fields['confidence'] = confidence.toStringAsFixed(2);
    }
    if (latitude != null && longitude != null) {
      request.fields['latitude'] = latitude.toString();
      request.fields['longitude'] = longitude.toString();
    }
    if (userId != null && userId.isNotEmpty) {
      request.fields['user_id'] = userId;
    }

    final streamed = await request.send().timeout(const Duration(seconds: 25));
    final body = await streamed.stream.bytesToString();
    if (streamed.statusCode != 200) {
      throw DetectionApiException(streamed.statusCode, _extractError(body));
    }

    final json = jsonDecode(body) as Map<String, dynamic>;
    return DetectionResponseModel.fromJson(
      json,
      localCapturedBytes: imageBytes,
    );
  }

  Future<Map<String, dynamic>> submitReport({
    required String userId,
    required String userName,
    required String userEmail,
    required String damageType,
    required double confidence,
    required String severity,
    required double severityScore,
    required double latitude,
    required double longitude,
    required String address,
    required String detectionSource,
    required List<DetectionBoxModel> detections,
    String imageUrl = '',
    Uint8List? imageBytes,
  }) async {
    final uri = Uri.parse('$baseUrl/api/v1/reports');
    final payload = {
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
      'image_base64': imageBytes != null ? base64Encode(imageBytes) : null,
      'detection_source': detectionSource,
      'detections': detections.map((d) => d.toJson()).toList(),
    };

    final res = await _client
        .post(
          uri,
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode(payload),
        )
        .timeout(const Duration(seconds: 15));

    if (res.statusCode != 200) {
      throw DetectionApiException(res.statusCode, _extractError(res.body));
    }
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<List<DamageReportModel>> fetchReports({
    String? userId,
    String? status,
    String? severity,
  }) async {
    final query = <String, String>{};
    if (userId != null && userId.isNotEmpty) query['user_id'] = userId;
    if (status != null && status.isNotEmpty && status != 'All') {
      query['status'] = status;
    }
    if (severity != null && severity.isNotEmpty && severity != 'All') {
      query['severity'] = severity;
    }

    final uri =
        Uri.parse('$baseUrl/api/v1/reports').replace(queryParameters: query);
    final res = await _client.get(uri).timeout(const Duration(seconds: 12));
    if (res.statusCode != 200) {
      throw DetectionApiException(res.statusCode, _extractError(res.body));
    }

    final list = jsonDecode(res.body) as List<dynamic>;
    return list
        .map((e) => DamageReportModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<DashboardStatsModel> fetchDashboardStats() async {
    final uri = Uri.parse('$baseUrl/api/v1/reports/stats');
    final res = await _client.get(uri).timeout(const Duration(seconds: 10));
    if (res.statusCode != 200) {
      throw DetectionApiException(res.statusCode, _extractError(res.body));
    }
    return DashboardStatsModel.fromJson(
      jsonDecode(res.body) as Map<String, dynamic>,
    );
  }

  Future<DamageReportModel> updateReportStatus({
    required String reportId,
    required String status,
    String? adminNotes,
  }) async {
    final uri = Uri.parse('$baseUrl/api/v1/reports/$reportId/status');
    final res = await _client
        .patch(
          uri,
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'status': status,
            if (adminNotes != null) 'admin_notes': adminNotes,
          }),
        )
        .timeout(const Duration(seconds: 10));

    if (res.statusCode != 200) {
      throw DetectionApiException(res.statusCode, _extractError(res.body));
    }
    return DamageReportModel.fromJson(
      jsonDecode(res.body) as Map<String, dynamic>,
    );
  }

  String _extractError(String body) {
    try {
      final decoded = jsonDecode(body);
      if (decoded is Map && decoded['detail'] != null) {
        return decoded['detail'].toString();
      }
    } catch (_) {}
    return body.isNotEmpty ? body : 'Unexpected server error.';
  }
}
