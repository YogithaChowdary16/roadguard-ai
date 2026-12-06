import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:provider/provider.dart';

import '../config/theme.dart';
import '../services/auth_service.dart';
import '../services/detection_api_service.dart';
import '../services/location_service.dart';
import 'detection_results_screen.dart';

class ImageUploadScreen extends StatefulWidget {
  const ImageUploadScreen({super.key});

  @override
  State<ImageUploadScreen> createState() => _ImageUploadScreenState();
}

class _ImageUploadScreenState extends State<ImageUploadScreen> {
  final _picker = ImagePicker();
  final _apiService = DetectionApiService();
  final _locationService = LocationService();

  Uint8List? _selectedBytes;
  String _selectedFilename = 'road_image.jpg';
  bool _autoReportWithGps = true;
  bool _isAnalyzing = false;
  double _confidenceThreshold = 0.35;
  CapturedLocation? _location;

  Future<void> _pickImage(ImageSource source) async {
    try {
      final picked = await _picker.pickImage(
        source: source,
        maxWidth: 1600,
        imageQuality: 90,
      );
      if (picked == null) return;
      final bytes = await picked.readAsBytes();
      setState(() {
        _selectedBytes = bytes;
        _selectedFilename = picked.name;
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not pick image: $e')),
      );
    }
  }

  Future<void> _runDetection() async {
    if (_selectedBytes == null) return;
    setState(() => _isAnalyzing = true);

    try {
      final user = context.read<AuthService>().currentUser;
      CapturedLocation? loc;
      if (_autoReportWithGps) {
        loc = await _locationService.getCurrentLocation();
        _location = loc;
      }

      final result = await _apiService.detectImageBytes(
        imageBytes: _selectedBytes!,
        filename: _selectedFilename,
        isLiveFrame: false,
        autoReport: _autoReportWithGps,
        confidence: _confidenceThreshold,
        latitude: loc?.latitude,
        longitude: loc?.longitude,
        userId: user?.uid ?? 'anonymous',
        userName: user?.name ?? 'Field Reporter',
        userEmail: user?.email ?? '',
        address: loc?.address ?? '',
        includeAnnotatedImage: true,
      );

      if (!mounted) return;
      setState(() => _isAnalyzing = false);
      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => DetectionResultsScreen(
            result: result,
            latitude: loc?.latitude,
            longitude: loc?.longitude,
            address: loc?.address ?? '',
            detectionSource: 'image_upload',
          ),
        ),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _isAnalyzing = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Detection error: $e'),
          backgroundColor: AppTheme.severityHigh,
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Image-Based Detection')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Container(
              height: 260,
              decoration: BoxDecoration(
                color: AppTheme.softSky.withValues(alpha: 0.45),
                borderRadius: BorderRadius.circular(18),
                border: Border.all(color: AppTheme.lightBlue, width: 1.5),
              ),
              child: _selectedBytes == null
                  ? const Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Icon(
                          Icons.add_photo_alternate_rounded,
                          size: 54,
                          color: AppTheme.darkBlue,
                        ),
                        SizedBox(height: 10),
                        Text(
                          'Upload a road photo for YOLO11 analysis',
                          style: TextStyle(
                            color: AppTheme.darkBlue,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ],
                    )
                  : ClipRRect(
                      borderRadius: BorderRadius.circular(16),
                      child: Image.memory(
                        _selectedBytes!,
                        fit: BoxFit.cover,
                        width: double.infinity,
                      ),
                    ),
            ),
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed:
                        _isAnalyzing ? null : () => _pickImage(ImageSource.gallery),
                    icon: const Icon(Icons.photo_library_rounded),
                    label: const Text('Gallery'),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed:
                        _isAnalyzing ? null : () => _pickImage(ImageSource.camera),
                    icon: const Icon(Icons.camera_alt_rounded),
                    label: const Text('Take Photo'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 18),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text(
                          'Confidence Threshold',
                          style: TextStyle(
                            color: AppTheme.darkBlue,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        Text(
                          '${(_confidenceThreshold * 100).toStringAsFixed(0)}%',
                          style: const TextStyle(
                            color: AppTheme.accentBlue,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ],
                    ),
                    Slider(
                      value: _confidenceThreshold,
                      min: 0.15,
                      max: 0.85,
                      divisions: 14,
                      activeColor: AppTheme.darkBlue,
                      onChanged: (v) => setState(() => _confidenceThreshold = v),
                    ),
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text(
                        'Capture GPS & Auto-Generate Report',
                        style: TextStyle(
                          color: AppTheme.darkBlue,
                          fontWeight: FontWeight.w700,
                          fontSize: 14,
                        ),
                      ),
                      subtitle: const Text(
                        'Automatically tags coordinates and avoids duplicates',
                        style: TextStyle(fontSize: 12),
                      ),
                      value: _autoReportWithGps,
                      onChanged: (v) => setState(() => _autoReportWithGps = v),
                    ),
                    if (_location != null)
                      Text(
                        'Last GPS: ${_location!.latitude.toStringAsFixed(5)}, ${_location!.longitude.toStringAsFixed(5)}',
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppTheme.slateText,
                        ),
                      ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 20),
            ElevatedButton.icon(
              onPressed:
                  (_selectedBytes == null || _isAnalyzing) ? null : _runDetection,
              icon: _isAnalyzing
                  ? const SizedBox(
                      height: 18,
                      width: 18,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: AppTheme.pureWhite,
                      ),
                    )
                  : const Icon(Icons.auto_awesome_rounded),
              label: Text(_isAnalyzing ? 'Analyzing with YOLO11...' : 'Detect Road Damage'),
            ),
          ],
        ),
      ),
    );
  }
}
