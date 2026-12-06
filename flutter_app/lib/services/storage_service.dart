import 'dart:typed_data';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_storage/firebase_storage.dart';
import 'package:uuid/uuid.dart';

class StorageService {
  bool get _firebaseReady => Firebase.apps.isNotEmpty;

  /// Upload captured road damage JPEG bytes to Firebase Storage when configured.
  /// Returns null if Firebase Storage is not initialized (FastAPI upload fallback is used).
  Future<String?> uploadDamageImage(Uint8List imageBytes,
      {String folder = 'damage_reports'}) async {
    if (!_firebaseReady) {
      return null;
    }

    try {
      final fileName =
          '${DateTime.now().millisecondsSinceEpoch}_${const Uuid().v4().substring(0, 8)}.jpg';
      final ref = FirebaseStorage.instance.ref().child('$folder/$fileName');
      await ref.putData(
        imageBytes,
        SettableMetadata(contentType: 'image/jpeg'),
      );
      return await ref.getDownloadURL();
    } catch (_) {
      return null;
    }
  }
}
