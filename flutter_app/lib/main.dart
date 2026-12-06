import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'config/firebase_options.dart';
import 'config/theme.dart';
import 'screens/home_dashboard_screen.dart';
import 'screens/welcome_screen.dart';
import 'services/auth_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Initialize Firebase when valid options / google-services.json are configured.
  try {
    if (DefaultFirebaseOptions.isConfigured) {
      await Firebase.initializeApp(
        options: DefaultFirebaseOptions.currentPlatform,
      );
    } else {
      await Firebase.initializeApp();
    }
  } catch (_) {
    // App safely runs with FastAPI backend session & storage fallback until Firebase is linked.
  }

  final authService = AuthService();
  await authService.restoreSession();

  runApp(
    ChangeNotifierProvider<AuthService>.value(
      value: authService,
      child: const RoadGuardApp(),
    ),
  );
}

class RoadGuardApp extends StatelessWidget {
  const RoadGuardApp({super.key});

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthService>();

    return MaterialApp(
      title: 'RoadGuard AI',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.lightTheme(),
      home: auth.isAuthenticated
          ? const HomeDashboardScreen()
          : const WelcomeScreen(),
    );
  }
}
