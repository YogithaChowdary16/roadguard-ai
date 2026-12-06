import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../config/theme.dart';
import '../models/report_model.dart';
import '../services/auth_service.dart';
import '../services/firestore_service.dart';
import '../widgets/severity_badge.dart';
import '../widgets/status_badge.dart';
import 'gps_map_screen.dart';

class MyReportsScreen extends StatefulWidget {
  const MyReportsScreen({super.key});

  @override
  State<MyReportsScreen> createState() => _MyReportsScreenState();
}

class _MyReportsScreenState extends State<MyReportsScreen> {
  final _firestoreService = FirestoreService();
  List<DamageReportModel> _reports = const [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadReports();
  }

  Future<void> _loadReports() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final user = context.read<AuthService>().currentUser;
      final list = await _firestoreService.getReports(userId: user?.uid);
      if (!mounted) return;
      setState(() {
        _reports = list;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = e.toString();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final df = DateFormat('dd MMM yyyy, hh:mm a');

    return Scaffold(
      appBar: AppBar(
        title: const Text('My Reports'),
        actions: [
          IconButton(
            onPressed: _loadReports,
            icon: const Icon(Icons.refresh_rounded),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Text(_error!, textAlign: TextAlign.center),
                  ),
                )
              : _reports.isEmpty
                  ? const Center(
                      child: Text(
                        'No road damage reports submitted yet.',
                        style: TextStyle(color: AppTheme.slateText),
                      ),
                    )
                  : RefreshIndicator(
                      onRefresh: _loadReports,
                      child: ListView.builder(
                        padding: const EdgeInsets.all(16),
                        itemCount: _reports.length,
                        itemBuilder: (context, index) {
                          final r = _reports[index];
                          return Card(
                            margin: const EdgeInsets.only(bottom: 14),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                if (r.imageUrl.isNotEmpty)
                                  ClipRRect(
                                    borderRadius: const BorderRadius.vertical(
                                      top: Radius.circular(16),
                                    ),
                                    child: Image.network(
                                      r.imageUrl,
                                      height: 170,
                                      width: double.infinity,
                                      fit: BoxFit.cover,
                                      errorBuilder: (_, __, ___) => Container(
                                        height: 110,
                                        color: AppTheme.softSky,
                                        child: const Center(
                                          child: Icon(
                                            Icons.broken_image_outlined,
                                            color: AppTheme.darkBlue,
                                          ),
                                        ),
                                      ),
                                    ),
                                  ),
                                Padding(
                                  padding: const EdgeInsets.all(14),
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Row(
                                        mainAxisAlignment:
                                            MainAxisAlignment.spaceBetween,
                                        children: [
                                          Expanded(
                                            child: Text(
                                              r.damageType,
                                              style: const TextStyle(
                                                color: AppTheme.darkBlue,
                                                fontSize: 17,
                                                fontWeight: FontWeight.w800,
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
                                          const SizedBox(width: 10),
                                          Text(
                                            'Conf: ${(r.confidence * 100).toStringAsFixed(1)}%',
                                            style: const TextStyle(
                                              color: AppTheme.slateText,
                                              fontSize: 12.5,
                                              fontWeight: FontWeight.w600,
                                            ),
                                          ),
                                        ],
                                      ),
                                      const SizedBox(height: 8),
                                      Text(
                                        r.address.isNotEmpty
                                            ? r.address
                                            : '${r.latitude.toStringAsFixed(5)}, ${r.longitude.toStringAsFixed(5)}',
                                        style: const TextStyle(
                                          color: AppTheme.darkBlue,
                                          fontSize: 13,
                                        ),
                                      ),
                                      const SizedBox(height: 4),
                                      Text(
                                        df.format(r.createdAt.toLocal()),
                                        style: const TextStyle(
                                          color: AppTheme.slateText,
                                          fontSize: 12,
                                        ),
                                      ),
                                      const SizedBox(height: 10),
                                      Align(
                                        alignment: Alignment.centerRight,
                                        child: TextButton.icon(
                                          onPressed: () {
                                            Navigator.of(context).push(
                                              MaterialPageRoute(
                                                builder: (_) => GpsMapScreen(
                                                  focusLat: r.latitude,
                                                  focusLon: r.longitude,
                                                ),
                                              ),
                                            );
                                          },
                                          icon: const Icon(
                                              Icons.location_on_rounded),
                                          label: const Text('View on Map'),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                          );
                        },
                      ),
                    ),
    );
  }
}
