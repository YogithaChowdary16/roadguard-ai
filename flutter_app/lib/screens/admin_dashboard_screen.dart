import 'package:flutter/material.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:intl/intl.dart';

import '../config/theme.dart';
import '../models/report_model.dart';
import '../services/firestore_service.dart';
import '../widgets/severity_badge.dart';
import '../widgets/status_badge.dart';
import '../widgets/summary_stat_card.dart';
import 'gps_map_screen.dart';

class AdminDashboardScreen extends StatefulWidget {
  const AdminDashboardScreen({super.key});

  @override
  State<AdminDashboardScreen> createState() => _AdminDashboardScreenState();
}

class _AdminDashboardScreenState extends State<AdminDashboardScreen> {
  final _firestoreService = FirestoreService();

  DashboardStatsModel? _stats;
  List<DamageReportModel> _reports = const [];
  String _selectedStatusFilter = 'All';
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _loadAdminData();
  }

  Future<void> _loadAdminData() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        _firestoreService.getDashboardStats(),
        _firestoreService.getReports(
          status: _selectedStatusFilter == 'All' ? null : _selectedStatusFilter,
        ),
      ]);
      if (!mounted) return;
      setState(() {
        _stats = results[0] as DashboardStatsModel;
        _reports = results[1] as List<DamageReportModel>;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loading = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Failed to load admin data: $e')),
      );
    }
  }

  Future<void> _updateStatus(DamageReportModel report, String newStatus) async {
    try {
      await _firestoreService.updateReportStatus(
        reportId: report.id,
        status: newStatus,
      );
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Updated ${report.id} to $newStatus'),
          backgroundColor: AppTheme.darkBlue,
        ),
      );
      await _loadAdminData();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Status update failed: $e'),
          backgroundColor: AppTheme.severityHigh,
        ),
      );
    }
  }

  Set<Marker> _buildMarkers() {
    return _reports
        .map(
          (r) => Marker(
            markerId: MarkerId(r.id),
            position: LatLng(r.latitude, r.longitude),
            icon: BitmapDescriptor.defaultMarkerWithHue(
              r.status == 'Repaired'
                  ? BitmapDescriptor.hueGreen
                  : r.severity == 'High'
                      ? BitmapDescriptor.hueRed
                      : BitmapDescriptor.hueAzure,
            ),
            infoWindow: InfoWindow(
              title: '${r.damageType} • ${r.severity}',
              snippet: r.status,
            ),
          ),
        )
        .toSet();
  }

  @override
  Widget build(BuildContext context) {
    final df = DateFormat('dd MMM, hh:mm a');
    final center = _reports.isNotEmpty
        ? LatLng(_reports.first.latitude, _reports.first.longitude)
        : const LatLng(17.385044, 78.486671);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Admin Dashboard'),
        actions: [
          IconButton(
            tooltip: 'Full Map View',
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute(builder: (_) => const GpsMapScreen()),
              );
            },
            icon: const Icon(Icons.map_outlined),
          ),
          IconButton(
            onPressed: _loadAdminData,
            icon: const Icon(Icons.refresh_rounded),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _loadAdminData,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  GridView.count(
                    crossAxisCount: 2,
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    crossAxisSpacing: 10,
                    mainAxisSpacing: 10,
                    childAspectRatio: 1.45,
                    children: [
                      SummaryStatCard(
                        label: 'Total Damages',
                        value: '${_stats?.totalReports ?? 0}',
                        icon: Icons.assessment_rounded,
                        accentColor: AppTheme.darkBlue,
                      ),
                      SummaryStatCard(
                        label: 'Pending Reports',
                        value: '${_stats?.pendingReports ?? 0}',
                        icon: Icons.hourglass_top_rounded,
                        accentColor: AppTheme.statusPending,
                      ),
                      SummaryStatCard(
                        label: 'In Progress',
                        value: '${_stats?.inProgressReports ?? 0}',
                        icon: Icons.construction_rounded,
                        accentColor: AppTheme.statusInProgress,
                      ),
                      SummaryStatCard(
                        label: 'Repaired Roads',
                        value: '${_stats?.repairedReports ?? 0}',
                        icon: Icons.check_circle_rounded,
                        accentColor: AppTheme.statusRepaired,
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(18),
                    child: SizedBox(
                      height: 210,
                      child: GoogleMap(
                        initialCameraPosition:
                            CameraPosition(target: center, zoom: 12),
                        markers: _buildMarkers(),
                        zoomControlsEnabled: false,
                      ),
                    ),
                  ),
                  const SizedBox(height: 16),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: ['All', 'Pending', 'In Progress', 'Repaired']
                          .map(
                            (st) => Padding(
                              padding: const EdgeInsets.only(right: 8),
                              child: ChoiceChip(
                                label: Text(st),
                                selected: _selectedStatusFilter == st,
                                selectedColor: AppTheme.softSky,
                                onSelected: (_) {
                                  setState(() => _selectedStatusFilter = st);
                                  _loadAdminData();
                                },
                              ),
                            ),
                          )
                          .toList(),
                    ),
                  ),
                  const SizedBox(height: 12),
                  if (_reports.isEmpty)
                    const Padding(
                      padding: EdgeInsets.all(24),
                      child: Center(
                        child: Text('No reports match this status filter.'),
                      ),
                    )
                  else
                    ..._reports.map(
                      (r) => Card(
                        margin: const EdgeInsets.only(bottom: 12),
                        child: Padding(
                          padding: const EdgeInsets.all(14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                mainAxisAlignment:
                                    MainAxisAlignment.spaceBetween,
                                children: [
                                  Expanded(
                                    child: Text(
                                      '${r.damageType} • ${r.id}',
                                      style: const TextStyle(
                                        color: AppTheme.darkBlue,
                                        fontWeight: FontWeight.w800,
                                        fontSize: 15,
                                      ),
                                    ),
                                  ),
                                  StatusBadge(status: r.status),
                                ],
                              ),
                              const SizedBox(height: 8),
                              Row(
                                children: [
                                  SeverityBadge(
                                    severity: r.severity,
                                    compact: true,
                                  ),
                                  const SizedBox(width: 8),
                                  Text(
                                    'By ${r.userName} • ${df.format(r.createdAt.toLocal())}',
                                    style: const TextStyle(
                                      color: AppTheme.slateText,
                                      fontSize: 12,
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 6),
                              Text(
                                'GPS: ${r.latitude.toStringAsFixed(5)}, ${r.longitude.toStringAsFixed(5)}',
                                style: const TextStyle(
                                  color: AppTheme.darkBlue,
                                  fontSize: 12.5,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                              const SizedBox(height: 10),
                              Row(
                                mainAxisAlignment:
                                    MainAxisAlignment.spaceBetween,
                                children: [
                                  const Text(
                                    'Update Status:',
                                    style: TextStyle(
                                      color: AppTheme.darkBlue,
                                      fontWeight: FontWeight.w700,
                                      fontSize: 13,
                                    ),
                                  ),
                                  DropdownButton<String>(
                                    value: r.status,
                                    underline: const SizedBox.shrink(),
                                    items: const [
                                      DropdownMenuItem(
                                        value: 'Pending',
                                        child: Text('Pending'),
                                      ),
                                      DropdownMenuItem(
                                        value: 'In Progress',
                                        child: Text('In Progress'),
                                      ),
                                      DropdownMenuItem(
                                        value: 'Repaired',
                                        child: Text('Repaired'),
                                      ),
                                    ],
                                    onChanged: (value) {
                                      if (value != null && value != r.status) {
                                        _updateStatus(r, value);
                                      }
                                    },
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ),
    );
  }
}
