import 'package:flutter/material.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';

import '../config/theme.dart';
import '../models/report_model.dart';
import '../services/firestore_service.dart';
import '../services/location_service.dart';
import '../widgets/severity_badge.dart';
import '../widgets/status_badge.dart';

class GpsMapScreen extends StatefulWidget {
  final double? focusLat;
  final double? focusLon;

  const GpsMapScreen({super.key, this.focusLat, this.focusLon});

  @override
  State<GpsMapScreen> createState() => _GpsMapScreenState();
}

class _GpsMapScreenState extends State<GpsMapScreen> {
  final _firestoreService = FirestoreService();
  final _locationService = LocationService();

  GoogleMapController? _mapController;
  List<DamageReportModel> _reports = const [];
  String _statusFilter = 'All';
  bool _loading = true;
  LatLng _initialCenter = const LatLng(17.385044, 78.486671);

  @override
  void initState() {
    super.initState();
    if (widget.focusLat != null && widget.focusLon != null) {
      _initialCenter = LatLng(widget.focusLat!, widget.focusLon!);
    }
    _loadData();
  }

  Future<void> _loadData() async {
    setState(() => _loading = true);
    try {
      final reports = await _firestoreService.getReports(
        status: _statusFilter == 'All' ? null : _statusFilter,
      );
      if (widget.focusLat == null && reports.isNotEmpty) {
        _initialCenter = LatLng(reports.first.latitude, reports.first.longitude);
      } else if (widget.focusLat == null) {
        try {
          final loc = await _locationService.getCurrentLocation(
            resolveAddress: false,
          );
          _initialCenter = LatLng(loc.latitude, loc.longitude);
        } catch (_) {}
      }

      if (!mounted) return;
      setState(() {
        _reports = reports;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loading = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Failed to load map pins: $e')),
      );
    }
  }

  Set<Marker> _buildMarkers() {
    return _reports.map((report) {
      final hue = _markerHue(report.severity, report.status);
      return Marker(
        markerId: MarkerId(report.id),
        position: LatLng(report.latitude, report.longitude),
        icon: BitmapDescriptor.defaultMarkerWithHue(hue),
        infoWindow: InfoWindow(
          title: '${report.damageType} (${report.severity})',
          snippet: 'Status: ${report.status}',
        ),
        onTap: () => _showReportBottomSheet(report),
      );
    }).toSet();
  }

  double _markerHue(String severity, String status) {
    if (status == 'Repaired') return BitmapDescriptor.hueGreen;
    switch (severity.toLowerCase()) {
      case 'high':
        return BitmapDescriptor.hueRed;
      case 'medium':
        return BitmapDescriptor.hueOrange;
      default:
        return BitmapDescriptor.hueAzure;
    }
  }

  void _showReportBottomSheet(DamageReportModel report) {
    showModalBottomSheet(
      context: context,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
      ),
      builder: (_) => Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  report.damageType,
                  style: const TextStyle(
                    color: AppTheme.darkBlue,
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                StatusBadge(status: report.status),
              ],
            ),
            const SizedBox(height: 8),
            SeverityBadge(severity: report.severity),
            const SizedBox(height: 10),
            Text(
              'Confidence: ${(report.confidence * 100).toStringAsFixed(1)}%',
              style: const TextStyle(color: AppTheme.slateText),
            ),
            const SizedBox(height: 4),
            Text(
              'GPS: ${report.latitude.toStringAsFixed(5)}, ${report.longitude.toStringAsFixed(5)}',
              style: const TextStyle(
                color: AppTheme.darkBlue,
                fontWeight: FontWeight.w600,
              ),
            ),
            if (report.address.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(report.address, style: const TextStyle(color: AppTheme.slateText)),
            ],
            if (report.imageUrl.isNotEmpty) ...[
              const SizedBox(height: 12),
              ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: Image.network(
                  report.imageUrl,
                  height: 140,
                  width: double.infinity,
                  fit: BoxFit.cover,
                  errorBuilder: (_, __, ___) => const SizedBox.shrink(),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('GPS Damage Map'),
        actions: [
          IconButton(
            onPressed: _loadData,
            icon: const Icon(Icons.refresh_rounded),
          ),
        ],
      ),
      body: Column(
        children: [
          Container(
            color: AppTheme.pureWhite,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: ['All', 'Pending', 'In Progress', 'Repaired']
                    .map(
                      (status) => Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: ChoiceChip(
                          label: Text(status),
                          selected: _statusFilter == status,
                          selectedColor: AppTheme.softSky,
                          onSelected: (_) {
                            setState(() => _statusFilter = status);
                            _loadData();
                          },
                        ),
                      ),
                    )
                    .toList(),
              ),
            ),
          ),
          Expanded(
            child: Stack(
              children: [
                GoogleMap(
                  initialCameraPosition: CameraPosition(
                    target: _initialCenter,
                    zoom: widget.focusLat != null ? 17 : 13,
                  ),
                  onMapCreated: (c) => _mapController = c,
                  myLocationEnabled: true,
                  myLocationButtonEnabled: true,
                  markers: _buildMarkers(),
                ),
                if (_loading)
                  const Center(child: CircularProgressIndicator()),
              ],
            ),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.small(
        backgroundColor: AppTheme.darkBlue,
        foregroundColor: AppTheme.pureWhite,
        onPressed: () async {
          try {
            final loc = await _locationService.getCurrentLocation(
              resolveAddress: false,
            );
            _mapController?.animateCamera(
              CameraUpdate.newLatLngZoom(
                LatLng(loc.latitude, loc.longitude),
                16,
              ),
            );
          } catch (_) {}
        },
        child: const Icon(Icons.my_location_rounded),
      ),
    );
  }
}
