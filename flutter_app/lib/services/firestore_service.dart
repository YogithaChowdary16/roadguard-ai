import 'dart:typed_data';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_core/firebase_core.dart';

import '../models/detection_model.dart';
import '../models/report_model.dart';
import 'detection_api_service.dart';
import 'storage_service.dart';

/// Unified repository bridging Firebase Firestore/Storage and FastAPI backend.
class FirestoreService {
  final DetectionApiService _apiService;
  final StorageService _storageService;

  FirestoreService({
    DetectionApiService? apiService,
    StorageService? storageService,
  })  : _apiService = apiService ?? DetectionApiService(),
        _storageService = storageService ?? StorageService();

  bool get _firebaseReady => Firebase.apps.isNotEmpty;

  Future<Map<String, dynamic>> createReport({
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
    Uint8List? imageBytes,
    String existingImageUrl = '',
  }) async {
    var imageUrl = existingImageUrl;
    if (imageUrl.isEmpty && imageBytes != null) {
      final uploaded = await _storageService.uploadDamageImage(imageBytes);
      if (uploaded != null) {
        imageUrl = uploaded;
      }
    }

    // FastAPI handles server-side Haversine deduplication & Firestore Admin / fallback storage.
    final result = await _apiService.submitReport(
      userId: userId,
      userName: userName,
      userEmail: userEmail,
      damageType: damageType,
      confidence: confidence,
      severity: severity,
      severityScore: severityScore,
      latitude: latitude,
      longitude: longitude,
      address: address,
      detectionSource: detectionSource,
      detections: detections,
      imageUrl: imageUrl,
      imageBytes: imageUrl.isEmpty ? imageBytes : null,
    );

    // Mirror directly to client Firestore SDK if Firebase is active and report is new.
    if (_firebaseReady && result['created'] == true && result['report'] != null) {
      try {
        final reportData = Map<String, dynamic>.from(result['report'] as Map);
        await FirebaseFirestore.instance
            .collection('road_damage_reports')
            .doc(reportData['id'].toString())
            .set(reportData, SetOptions(merge: true));
      } catch (_) {
        // Backend repository remains authoritative if client Firestore rules reject.
      }
    }

    return result;
  }

  Future<List<DamageReportModel>> getReports({
    String? userId,
    String? status,
    String? severity,
  }) async {
    try {
      return await _apiService.fetchReports(
        userId: userId,
        status: status,
        severity: severity,
      );
    } catch (e) {
      if (_firebaseReady) {
        Query<Map<String, dynamic>> query =
            FirebaseFirestore.instance.collection('road_damage_reports');
        if (userId != null && userId.isNotEmpty) {
          query = query.where('user_id', isEqualTo: userId);
        }
        final snap = await query.get();
        return snap.docs
            .map((d) => DamageReportModel.fromJson({...d.data(), 'id': d.id}))
            .toList();
      }
      rethrow;
    }
  }

  Future<DashboardStatsModel> getDashboardStats() async {
    return _apiService.fetchDashboardStats();
  }

  Future<DamageReportModel> updateReportStatus({
    required String reportId,
    required String status,
    String? adminNotes,
  }) async {
    final updated = await _apiService.updateReportStatus(
      reportId: reportId,
      status: status,
      adminNotes: adminNotes,
    );

    if (_firebaseReady) {
      try {
        await FirebaseFirestore.instance
            .collection('road_damage_reports')
            .doc(reportId)
            .update({
          'status': status,
          'updated_at': DateTime.now().toIso8601String(),
          if (adminNotes != null) 'notes': adminNotes,
        });
      } catch (_) {}
    }

    return updated;
  }
}
