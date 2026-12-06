import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../config/theme.dart';
import '../models/detection_model.dart';
import '../services/auth_service.dart';
import '../services/firestore_service.dart';
import '../services/location_service.dart';
import '../widgets/bounding_box_painter.dart';
import '../widgets/severity_badge.dart';
import 'gps_map_screen.dart';

class DetectionResultsScreen extends StatefulWidget {
  final DetectionResponseModel result;
  final double? latitude;
  final double? longitude;
  final String address;
  final String detectionSource;

  const DetectionResultsScreen({
    super.key,
    required this.result,
    this.latitude,
    this.longitude,
    this.address = '',
    this.detectionSource = 'image_upload',
  });

  @override
  State<DetectionResultsScreen> createState() => _DetectionResultsScreenState();
}

class _DetectionResultsScreenState extends State<DetectionResultsScreen> {
  final _firestoreService = FirestoreService();
  final _locationService = LocationService();

  bool _submitting = false;
  late bool _reportCreated;
  late bool _isDuplicate;
  String? _reportMessage;
  double? _lat;
  double? _lon;
  String _address = '';

  @override
  void initState() {
    super.initState();
    _reportCreated = widget.result.reportCreated;
    _isDuplicate = widget.result.isDuplicate;
    _lat = widget.latitude;
    _lon = widget.longitude;
    _address = widget.address;

    if (_reportCreated) {
      _reportMessage =
          'Automatic report saved (${widget.result.reportJson?['id'] ?? 'New Report'}).';
    } else if (_isDuplicate) {
      _reportMessage =
          'Duplicate report prevented: active report ${widget.result.duplicateOfReportId ?? ''} already exists nearby.';
    }
  }

  Uint8List? _displayBytes() {
    if (widget.result.annotatedImageBase64 != null &&
        widget.result.annotatedImageBase64!.isNotEmpty) {
      return base64Decode(widget.result.annotatedImageBase64!);
    }
    return widget.result.localCapturedBytes;
  }

  Future<void> _submitManually() async {
    if (!widget.result.damageDetected) return;
    setState(() => _submitting = true);
    try {
      if (_lat == null || _lon == null) {
        final loc = await _locationService.getCurrentLocation();
        _lat = loc.latitude;
        _lon = loc.longitude;
        _address = loc.address;
      }
      if (!mounted) return;
      final user = context.read<AuthService>().currentUser;
      final bestDet = widget.result.detections.reduce(
        (a, b) => a.severityScore >= b.severityScore ? a : b,
      );

      final outcome = await _firestoreService.createReport(
        userId: user?.uid ?? 'anonymous',
        userName: user?.name ?? 'Field Reporter',
        userEmail: user?.email ?? '',
        damageType: widget.result.primaryDamageType ?? bestDet.damageType,
        confidence: bestDet.confidence,
        severity: widget.result.overallSeverity,
        severityScore: widget.result.overallSeverityScore,
        latitude: _lat!,
        longitude: _lon!,
        address: _address,
        detectionSource: widget.detectionSource,
        detections: widget.result.detections,
        imageBytes: _displayBytes(),
      );

      if (!mounted) return;
      setState(() {
        _submitting = false;
        _reportCreated = outcome['created'] == true;
        _isDuplicate = outcome['is_duplicate'] == true;
        _reportMessage = outcome['message']?.toString();
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _submitting = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Failed to submit report: $e'),
          backgroundColor: AppTheme.severityHigh,
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final imageBytes = _displayBytes();
    final hasAnnotatedFromServer = widget.result.annotatedImageBase64 != null &&
        widget.result.annotatedImageBase64!.isNotEmpty;

    return Scaffold(
      appBar: AppBar(title: const Text('Detection Results')),
      body: ListView(
        padding: const EdgeInsets.all(18),
        children: [
          if (imageBytes != null)
            ClipRRect(
              borderRadius: BorderRadius.circular(18),
              child: AspectRatio(
                aspectRatio: widget.result.imageWidth > 0 &&
                        widget.result.imageHeight > 0
                    ? widget.result.imageWidth / widget.result.imageHeight
                    : 4 / 3,
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    Image.memory(imageBytes, fit: BoxFit.cover),
                    if (!hasAnnotatedFromServer &&
                        widget.result.detections.isNotEmpty)
                      CustomPaint(
                        painter: BoundingBoxPainter(
                          detections: widget.result.detections,
                        ),
                      ),
                  ],
                ),
              ),
            ),
          const SizedBox(height: 16),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Text(
                          !widget.result.roadDetected
                              ? 'Road Not Found'
                              : widget.result.damageDetected
                                  ? (widget.result.primaryDamageType ??
                                      'Road Damage Detected')
                                  : 'No Road Damage Detected',
                          style: TextStyle(
                            color: !widget.result.roadDetected
                                ? AppTheme.severityHigh
                                : AppTheme.darkBlue,
                            fontSize: 19,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ),
                      if (widget.result.damageDetected)
                        SeverityBadge(severity: widget.result.overallSeverity),
                    ],
                  ),
                  if (!widget.result.roadDetected) ...[
                    const SizedBox(height: 8),
                    Text(
                      widget.result.statusMessage,
                      style: const TextStyle(
                        color: AppTheme.severityHigh,
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                  const SizedBox(height: 8),
                  Text(
                    'Detections: ${widget.result.detectionCount}  •  Inference: ${widget.result.inferenceMs.toStringAsFixed(1)} ms',
                    style: const TextStyle(
                      color: AppTheme.slateText,
                      fontSize: 13,
                    ),
                  ),
                  if (_lat != null && _lon != null) ...[
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        const Icon(
                          Icons.location_on_rounded,
                          size: 16,
                          color: AppTheme.accentBlue,
                        ),
                        const SizedBox(width: 6),
                        Expanded(
                          child: Text(
                            _address.isNotEmpty
                                ? '$_address (${_lat!.toStringAsFixed(5)}, ${_lon!.toStringAsFixed(5)})'
                                : '${_lat!.toStringAsFixed(5)}, ${_lon!.toStringAsFixed(5)}',
                            style: const TextStyle(
                              color: AppTheme.darkBlue,
                              fontSize: 13,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
          ),
          if (_reportMessage != null) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: _reportCreated
                    ? AppTheme.statusRepaired.withValues(alpha: 0.12)
                    : AppTheme.softSky,
                borderRadius: BorderRadius.circular(14),
                border: Border.all(
                  color: _reportCreated
                      ? AppTheme.statusRepaired
                      : AppTheme.lightBlue,
                ),
              ),
              child: Text(
                _reportMessage!,
                style: const TextStyle(
                  color: AppTheme.darkBlue,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ],
          if (widget.result.detections.isNotEmpty) ...[
            const SizedBox(height: 18),
            const Text(
              'Detected Regions',
              style: TextStyle(
                color: AppTheme.darkBlue,
                fontSize: 16,
                fontWeight: FontWeight.w800,
              ),
            ),
            const SizedBox(height: 8),
            ...widget.result.detections.map(
              (d) => Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  leading: const CircleAvatar(
                    backgroundColor: AppTheme.softSky,
                    child: Icon(Icons.radar_rounded, color: AppTheme.darkBlue),
                  ),
                  title: Text(
                    d.damageType,
                    style: const TextStyle(
                      color: AppTheme.darkBlue,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  subtitle: Text(
                    'Confidence: ${(d.confidence * 100).toStringAsFixed(1)}%  •  Area: ${(d.areaRatio * 100).toStringAsFixed(2)}%',
                  ),
                  trailing: SeverityBadge(severity: d.severity, compact: true),
                ),
              ),
            ),
          ],
          const SizedBox(height: 16),
          if (widget.result.damageDetected && !_reportCreated && !_isDuplicate)
            ElevatedButton.icon(
              onPressed: _submitting ? null : _submitManually,
              icon: _submitting
                  ? const SizedBox(
                      height: 18,
                      width: 18,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: AppTheme.pureWhite,
                      ),
                    )
                  : const Icon(Icons.cloud_upload_rounded),
              label: const Text('Submit Road Damage Report'),
            ),
          if (_lat != null && _lon != null) ...[
            const SizedBox(height: 10),
            OutlinedButton.icon(
              onPressed: () {
                Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) => GpsMapScreen(
                      focusLat: _lat,
                      focusLon: _lon,
                    ),
                  ),
                );
              },
              icon: const Icon(Icons.map_rounded),
              label: const Text('View Location on Google Maps'),
            ),
          ],
        ],
      ),
    );
  }
}
