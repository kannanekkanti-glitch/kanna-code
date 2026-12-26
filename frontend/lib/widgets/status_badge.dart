import 'package:flutter/material.dart';

import '../app/theme.dart';

class StatusBadge extends StatelessWidget {
  final String label;
  final Color? color;

  const StatusBadge({super.key, required this.label, this.color});

  Color _resolveColor(BuildContext context) {
    if (color != null) return color!;
    switch (label.toLowerCase()) {
      case 'connected':
      case 'completed':
      case 'succeeded':
      case 'approved':
      case 'executed':
      case 'read':
        return KannaTheme.success;
      case 'awaiting_approval':
      case 'pending':
      case 'partial':
      case 'write':
        return KannaTheme.warning;
      case 'error':
      case 'failed':
      case 'denied':
      case 'revoked':
      case 'expired':
      case 'destructive':
      case 'invalidated':
        return KannaTheme.danger;
      default:
        return Theme.of(context).colorScheme.outline;
    }
  }

  @override
  Widget build(BuildContext context) {
    final tone = _resolveColor(context);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: tone.withOpacity(0.14),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: tone.withOpacity(0.45)),
      ),
      child: Text(
        label.replaceAll('_', ' ').toUpperCase(),
        style: TextStyle(
          color: tone,
          fontSize: 11,
          fontWeight: FontWeight.w700,
          letterSpacing: 0.4,
        ),
      ),
    );
  }
}
