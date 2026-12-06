import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../config/theme.dart';
import '../models/report_model.dart';
import '../services/auth_service.dart';
import '../services/detection_api_service.dart';
import '../services/firestore_service.dart';
import '../widgets/summary_stat_card.dart';
import 'admin_dashboard_screen.dart';
import 'gps_map_screen.dart';
import 'image_upload_screen.dart';
import 'live_detection_screen.dart';
import 'my_reports_screen.dart';
import 'welcome_screen.dart';

class HomeDashboardScreen extends StatefulWidget {
  const HomeDashboardScreen({super.key});

  @override
  State<HomeDashboardScreen> createState() => _HomeDashboardScreenState();
}

class _HomeDashboardScreenState extends State<HomeDashboardScreen> {
  final _firestoreService = FirestoreService();
  final _apiService = DetectionApiService();

  DashboardStatsModel? _stats;
  Map<String, dynamic>? _modelStatus;
  bool _loading = true;
  String? _statusNote;

  @override
  void initState() {
    super.initState();
    _loadDashboard();
  }

  Future<void> _loadDashboard() async {
    setState(() {
      _loading = true;
      _statusNote = null;
    });
    try {
      final results = await Future.wait([
        _firestoreService.getDashboardStats(),
        _apiService.getModelStatus(),
      ]);
      if (!mounted) return;
      setState(() {
        _stats = results[0] as DashboardStatsModel;
        _modelStatus = results[1] as Map<String, dynamic>;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _statusNote = 'Backend offline or unreachable: $e';
      });
    }
  }

  Future<void> _logout() async {
    await context.read<AuthService>().logout();
    if (!mounted) return;
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute(builder: (_) => const WelcomeScreen()),
      (route) => false,
    );
  }

  @override
  Widget build(BuildContext context) {
    final user = context.watch<AuthService>().currentUser;
    final modelLoaded = _modelStatus?['model_loaded'] == true;

    return Scaffold(
      appBar: AppBar(
        title: const Text('RoadGuard AI'),
        actions: [
          IconButton(
            tooltip: 'Refresh Dashboard',
            onPressed: _loadDashboard,
            icon: const Icon(Icons.refresh_rounded),
          ),
          IconButton(
            tooltip: 'Sign Out',
            onPressed: _logout,
            icon: const Icon(Icons.logout_rounded),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _loadDashboard,
        child: ListView(
          padding: const EdgeInsets.all(18),
          children: [
            // Hero Dark Blue Banner + Start Live Detection CTA
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                  colors: [AppTheme.darkBlue, AppTheme.midBlue],
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                ),
                borderRadius: BorderRadius.circular(20),
                boxShadow: [
                  BoxShadow(
                    color: AppTheme.darkBlue.withValues(alpha: 0.2),
                    blurRadius: 16,
                    offset: const Offset(0, 8),
                  ),
                ],
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Hello, ${user?.name ?? 'Inspector'}',
                              style: const TextStyle(
                                color: AppTheme.pureWhite,
                                fontSize: 20,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                            const SizedBox(height: 4),
                            Text(
                              user?.isAdmin == true
                                  ? 'Road Authority Admin Mode'
                                  : 'Real-Time Road Scanner Ready',
                              style: const TextStyle(
                                color: AppTheme.softSky,
                                fontSize: 13,
                              ),
                            ),
                          ],
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 6,
                        ),
                        decoration: BoxDecoration(
                          color: modelLoaded
                              ? AppTheme.statusRepaired.withValues(alpha: 0.22)
                              : AppTheme.severityMedium.withValues(alpha: 0.22),
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(
                            color: modelLoaded
                                ? AppTheme.statusRepaired
                                : AppTheme.severityMedium,
                          ),
                        ),
                        child: Text(
                          modelLoaded ? 'YOLO11 Ready' : 'Model Setup Needed',
                          style: TextStyle(
                            color: modelLoaded
                                ? const Color(0xFFA7F3D0)
                                : const Color(0xFFFDE68A),
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 18),
                  SizedBox(
                    width: double.infinity,
                    child: ElevatedButton.icon(
                      style: ElevatedButton.styleFrom(
                        backgroundColor: AppTheme.lightBlue,
                        foregroundColor: AppTheme.darkBlue,
                        padding: const EdgeInsets.symmetric(vertical: 15),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(14),
                        ),
                      ),
                      onPressed: () {
                        Navigator.of(context)
                            .push(
                              MaterialPageRoute(
                                builder: (_) => const LiveDetectionScreen(),
                              ),
                            )
                            .then((_) => _loadDashboard());
                      },
                      icon: const Icon(Icons.videocam_rounded, size: 24),
                      label: const Text(
                        'Start Live Detection',
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),

            if (_statusNote != null) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFFEF2F2),
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(
                    color: AppTheme.severityHigh.withValues(alpha: 0.4),
                  ),
                ),
                child: Text(
                  _statusNote!,
                  style: const TextStyle(
                    color: AppTheme.severityHigh,
                    fontSize: 12,
                  ),
                ),
              ),
            ],

            const SizedBox(height: 20),
            const Text(
              'Network Overview',
              style: TextStyle(
                color: AppTheme.darkBlue,
                fontSize: 17,
                fontWeight: FontWeight.w800,
              ),
            ),
            const SizedBox(height: 12),
            if (_loading)
              const Center(
                child: Padding(
                  padding: EdgeInsets.all(24),
                  child: CircularProgressIndicator(),
                ),
              )
            else
              GridView.count(
                crossAxisCount: 3,
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                crossAxisSpacing: 10,
                mainAxisSpacing: 10,
                childAspectRatio: 0.92,
                children: [
                  SummaryStatCard(
                    label: 'Detected',
                    value: '${_stats?.totalReports ?? 0}',
                    icon: Icons.warning_amber_rounded,
                    accentColor: AppTheme.accentBlue,
                  ),
                  SummaryStatCard(
                    label: 'Pending',
                    value: '${_stats?.pendingReports ?? 0}',
                    icon: Icons.pending_actions_rounded,
                    accentColor: AppTheme.statusPending,
                  ),
                  SummaryStatCard(
                    label: 'Repaired',
                    value: '${_stats?.repairedReports ?? 0}',
                    icon: Icons.verified_rounded,
                    accentColor: AppTheme.statusRepaired,
                  ),
                ],
              ),

            const SizedBox(height: 22),
            const Text(
              'Quick Actions',
              style: TextStyle(
                color: AppTheme.darkBlue,
                fontSize: 17,
                fontWeight: FontWeight.w800,
              ),
            ),
            const SizedBox(height: 12),
            _ActionTile(
              icon: Icons.upload_file_rounded,
              title: 'Image-Based Detection',
              subtitle: 'Upload a road photo and analyze damage with YOLO11',
              onTap: () {
                Navigator.of(context)
                    .push(
                      MaterialPageRoute(
                        builder: (_) => const ImageUploadScreen(),
                      ),
                    )
                    .then((_) => _loadDashboard());
              },
            ),
            const SizedBox(height: 10),
            _ActionTile(
              icon: Icons.map_rounded,
              title: 'GPS Damage Map',
              subtitle: 'View all detected potholes and cracks on Google Maps',
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute(builder: (_) => const GpsMapScreen()),
                );
              },
            ),
            const SizedBox(height: 10),
            _ActionTile(
              icon: Icons.assignment_rounded,
              title: 'My Reports',
              subtitle: 'Track your submitted damage images and repair status',
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute(builder: (_) => const MyReportsScreen()),
                );
              },
            ),
            const SizedBox(height: 10),
            _ActionTile(
              icon: Icons.admin_panel_settings_rounded,
              title: 'Admin Dashboard',
              subtitle:
                  'Manage road maintenance status, analytics & all GPS pins',
              highlighted: user?.isAdmin == true,
              onTap: () {
                Navigator.of(context)
                    .push(
                      MaterialPageRoute(
                        builder: (_) => const AdminDashboardScreen(),
                      ),
                    )
                    .then((_) => _loadDashboard());
              },
            ),
          ],
        ),
      ),
    );
  }
}

class _ActionTile extends StatelessWidget {
  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;
  final bool highlighted;

  const _ActionTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
    this.highlighted = false,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: highlighted ? AppTheme.softSky : AppTheme.pureWhite,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(
            color: highlighted ? AppTheme.lightBlue : const Color(0xFFE2E8F0),
          ),
        ),
        child: Row(
          children: [
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: AppTheme.darkBlue,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Icon(icon, color: AppTheme.lightBlue, size: 24),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: const TextStyle(
                      color: AppTheme.darkBlue,
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 3),
                  Text(
                    subtitle,
                    style: const TextStyle(
                      color: AppTheme.slateText,
                      fontSize: 12.5,
                    ),
                  ),
                ],
              ),
            ),
            const Icon(
              Icons.chevron_right_rounded,
              color: AppTheme.darkBlue,
            ),
          ],
        ),
      ),
    );
  }
}
