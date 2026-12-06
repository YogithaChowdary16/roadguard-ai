import 'package:flutter/material.dart';

import '../config/theme.dart';
import '../models/detection_model.dart';

class BoundingBoxPainter extends CustomPainter {
  final List<DetectionBoxModel> detections;

  const BoundingBoxPainter({required this.detections});

  @override
  void paint(Canvas canvas, Size size) {
    for (final det in detections) {
      if (det.normalizedXyxy.length < 4) continue;
      final left = det.normalizedXyxy[0] * size.width;
      final top = det.normalizedXyxy[1] * size.height;
      final right = det.normalizedXyxy[2] * size.width;
      final bottom = det.normalizedXyxy[3] * size.height;

      final color = _colorForSeverity(det.severity);
      final boxPaint = Paint()
        ..color = color
        ..style = PaintingStyle.stroke
        ..strokeWidth = 3.0;

      final rect = Rect.fromLTRB(left, top, right, bottom);
      canvas.drawRRect(
        RRect.fromRectAndRadius(rect, const Radius.circular(6)),
        boxPaint,
      );

      final label =
          '${det.damageType} ${(det.confidence * 100).toStringAsFixed(1)}%';
      final textSpan = TextSpan(
        text: label,
        style: const TextStyle(
          color: Colors.white,
          fontSize: 12,
          fontWeight: FontWeight.w700,
        ),
      );
      final tp = TextPainter(
        text: textSpan,
        textDirection: TextDirection.ltr,
      )..layout();

      final bgTop = (top - tp.height - 8).clamp(0.0, size.height - tp.height - 8);
      final bgRect = Rect.fromLTWH(
        left.clamp(0.0, (size.width - tp.width - 12).clamp(0.0, size.width)),
        bgTop,
        tp.width + 12,
        tp.height + 6,
      );

      canvas.drawRRect(
        RRect.fromRectAndRadius(bgRect, const Radius.circular(4)),
        Paint()..color = color,
      );
      tp.paint(canvas, Offset(bgRect.left + 6, bgRect.top + 3));
    }
  }

  Color _colorForSeverity(String severity) {
    switch (severity.toLowerCase()) {
      case 'high':
        return AppTheme.severityHigh;
      case 'medium':
        return AppTheme.severityMedium;
      default:
        return AppTheme.lightBlue;
    }
  }

  @override
  bool shouldRepaint(covariant BoundingBoxPainter oldDelegate) =>
      oldDelegate.detections != detections;
}
