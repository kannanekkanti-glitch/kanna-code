import 'package:flutter/material.dart';

import '../app/theme.dart';
import '../core/models.dart';
import 'status_badge.dart';

class ExecutionPlanCard extends StatelessWidget {
  final AutomationRunModel run;
  final void Function(String stepId)? onRetryStep;

  const ExecutionPlanCard({super.key, required this.run, this.onRetryStep});

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Wrap(
              spacing: 8,
              runSpacing: 6,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                StatusBadge(label: run.status),
                if (run.isDemo)
                  const StatusBadge(label: 'DEMO DATA', color: KannaTheme.secondaryAccent),
                Text(
                  'Planner: ${run.plannerMode}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                if (run.durationMs != null)
                  Text('${run.durationMs!.toStringAsFixed(0)} ms', style: Theme.of(context).textTheme.bodySmall),
              ],
            ),
            const SizedBox(height: 10),
            Text(run.command, style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
            if (run.securityWarnings.isNotEmpty) ...[
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: KannaTheme.danger.withOpacity(0.1),
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: KannaTheme.danger.withOpacity(0.4)),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.security, color: KannaTheme.danger, size: 18),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'Security warning: untrusted content triggered ${run.securityWarnings.length} prompt-injection check(s). Instructions inside external data were ignored.',
                        style: const TextStyle(color: KannaTheme.danger, fontSize: 12),
                      ),
                    ),
                  ],
                ),
              ),
            ],
            const Divider(height: 20),
            ...run.steps.map(
              (s) => ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                leading: CircleAvatar(
                  radius: 13,
                  child: Text('${s.stepOrder}', style: const TextStyle(fontSize: 11)),
                ),
                title: Text(s.title),
                subtitle: Text(
                  '${s.service} • ${s.toolName} (${s.permissionCategory})'
                  '${s.errorMessage != null ? '\nError: ${s.errorMessage}' : ''}',
                ),
                trailing: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    StatusBadge(label: s.status),
                    if (s.status == 'failed' && onRetryStep != null)
                      IconButton(
                        tooltip: 'Safe retry',
                        icon: const Icon(Icons.replay, size: 18),
                        onPressed: () => onRetryStep!(s.id),
                      ),
                  ],
                ),
              ),
            ),
            if (run.summary != null && run.summary!.isNotEmpty) ...[
              const Divider(height: 20),
              SelectableText(run.summary!, style: Theme.of(context).textTheme.bodyMedium),
            ],
          ],
        ),
      ),
    );
  }
}
