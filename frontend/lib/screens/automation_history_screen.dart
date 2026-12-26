import 'package:flutter/material.dart';

import '../state/kanna_controller.dart';
import '../widgets/empty_error_views.dart';
import '../widgets/execution_plan_card.dart';

class AutomationHistoryScreen extends StatelessWidget {
  final KannaController controller;

  const AutomationHistoryScreen({super.key, required this.controller});

  @override
  Widget build(BuildContext context) {
    final c = controller;
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text('Automation History', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
        const SizedBox(height: 6),
        Text(
          'Inspect execution plans, partial results, retries, and security warnings.',
          style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
        ),
        const SizedBox(height: 20),
        if (c.runs.isEmpty)
          const EmptyStateCard(
            icon: Icons.history,
            title: 'No automation runs yet',
            subtitle: 'Commands executed in the Assistant tab are recorded here with step-by-step auditability.',
          )
        else
          ...c.runs.map(
            (run) => ExecutionPlanCard(
              run: run,
              onRetryStep: (stepId) => c.retryStep(run.id, stepId),
            ),
          ),
      ],
    );
  }
}
