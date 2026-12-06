import 'dart:convert';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';

import '../config/app_config.dart';
import '../models/user_model.dart';

class AuthService extends ChangeNotifier {
  AppUserModel? _currentUser;
  bool _loading = false;
  String? _errorMessage;

  AppUserModel? get currentUser => _currentUser;
  bool get isLoading => _loading;
  String? get errorMessage => _errorMessage;
  bool get isAuthenticated => _currentUser != null;
  bool get firebaseReady => Firebase.apps.isNotEmpty;

  static const _prefsUserKey = 'roadguard_user_profile';

  Future<void> restoreSession() async {
    try {
      if (firebaseReady) {
        final fbUser = FirebaseAuth.instance.currentUser;
        if (fbUser != null) {
          await _loadProfileFromFirebaseOrBackend(
            uid: fbUser.uid,
            fallbackName: fbUser.displayName ?? 'RoadGuard User',
            fallbackEmail: fbUser.email ?? '',
          );
          notifyListeners();
          return;
        }
      }

      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(_prefsUserKey);
      if (raw != null && raw.isNotEmpty) {
        _currentUser =
            AppUserModel.fromJson(jsonDecode(raw) as Map<String, dynamic>);
      }
    } catch (_) {
      // Ignore corrupt cache and prompt login cleanly.
    }
    notifyListeners();
  }

  Future<bool> login({
    required String email,
    required String password,
    String expectedRole = 'user',
  }) async {
    _setLoading(true);
    _errorMessage = null;
    try {
      if (firebaseReady) {
        final credential = await FirebaseAuth.instance
            .signInWithEmailAndPassword(email: email.trim(), password: password);
        final user = credential.user;
        if (user == null) {
          throw Exception('Authentication succeeded without a user record.');
        }
        await _loadProfileFromFirebaseOrBackend(
          uid: user.uid,
          fallbackName: user.displayName ?? email.split('@').first,
          fallbackEmail: user.email ?? email.trim(),
          preferredRole: expectedRole,
        );
      } else {
        // Backend-synced session when Firebase project credentials are not yet configured.
        final uid = const Uuid().v5(Namespace.url.value, email.trim().toLowerCase());
        final profile = await _syncBackendProfile(
          uid: uid,
          name: email.split('@').first,
          email: email.trim(),
          role: expectedRole,
        );
        _currentUser = profile;
      }

      await _persistSession(_currentUser!);
      _setLoading(false);
      return true;
    } on FirebaseAuthException catch (e) {
      _errorMessage = e.message ?? 'Login failed (${e.code}).';
      _setLoading(false);
      return false;
    } catch (e) {
      _errorMessage = e.toString().replaceFirst('Exception: ', '');
      _setLoading(false);
      return false;
    }
  }

  Future<bool> register({
    required String name,
    required String email,
    required String password,
    String role = 'user',
  }) async {
    _setLoading(true);
    _errorMessage = null;
    try {
      late AppUserModel profile;
      if (firebaseReady) {
        final credential =
            await FirebaseAuth.instance.createUserWithEmailAndPassword(
          email: email.trim(),
          password: password,
        );
        final user = credential.user;
        if (user == null) {
          throw Exception('Failed to create Firebase user.');
        }
        await user.updateDisplayName(name.trim());

        profile = AppUserModel(
          uid: user.uid,
          name: name.trim(),
          email: email.trim(),
          role: role,
        );
        await FirebaseFirestore.instance
            .collection('users')
            .doc(user.uid)
            .set({
          ...profile.toJson(),
          'created_at': FieldValue.serverTimestamp(),
        });
        await _syncBackendProfile(
          uid: profile.uid,
          name: profile.name,
          email: profile.email,
          role: profile.role,
        );
      } else {
        final uid = const Uuid().v5(Namespace.url.value, email.trim().toLowerCase());
        profile = await _syncBackendProfile(
          uid: uid,
          name: name.trim(),
          email: email.trim(),
          role: role,
        );
      }

      _currentUser = profile;
      await _persistSession(profile);
      _setLoading(false);
      return true;
    } on FirebaseAuthException catch (e) {
      _errorMessage = e.message ?? 'Registration failed (${e.code}).';
      _setLoading(false);
      return false;
    } catch (e) {
      _errorMessage = e.toString().replaceFirst('Exception: ', '');
      _setLoading(false);
      return false;
    }
  }

  Future<void> logout() async {
    if (firebaseReady) {
      await FirebaseAuth.instance.signOut();
    }
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_prefsUserKey);
    _currentUser = null;
    notifyListeners();
  }

  Future<void> _loadProfileFromFirebaseOrBackend({
    required String uid,
    required String fallbackName,
    required String fallbackEmail,
    String preferredRole = 'user',
  }) async {
    try {
      final doc =
          await FirebaseFirestore.instance.collection('users').doc(uid).get();
      if (doc.exists && doc.data() != null) {
        _currentUser = AppUserModel.fromJson(doc.data()!);
        return;
      }
    } catch (_) {
      // Fall back to backend user profile endpoint.
    }

    _currentUser = await _syncBackendProfile(
      uid: uid,
      name: fallbackName,
      email: fallbackEmail,
      role: preferredRole,
    );
  }

  Future<AppUserModel> _syncBackendProfile({
    required String uid,
    required String name,
    required String email,
    required String role,
  }) async {
    try {
      final uri = Uri.parse('${AppConfig.apiBaseUrl}/api/v1/users/profile');
      final response = await http
          .post(
            uri,
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({
              'uid': uid,
              'name': name,
              'email': email,
              'role': role,
            }),
          )
          .timeout(const Duration(seconds: 6));
      if (response.statusCode == 200) {
        return AppUserModel.fromJson(
          jsonDecode(response.body) as Map<String, dynamic>,
        );
      }
    } catch (_) {
      // Allow local offline session record when FastAPI is unreachable during login.
    }
    return AppUserModel(uid: uid, name: name, email: email, role: role);
  }

  Future<void> _persistSession(AppUserModel user) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_prefsUserKey, jsonEncode(user.toJson()));
  }

  void _setLoading(bool value) {
    _loading = value;
    notifyListeners();
  }
}
