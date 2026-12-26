import 'package:flutter/material.dart';

import '../state/kanna_controller.dart';
import '../widgets/approval_card.dart';
import '../widgets/empty_error_views.dart';
import '../widgets/execution_plan_card.dart';

class ChatCommandScreen extends StatefulWidget {
  final KannaController controller;

  const ChatCommandScreen({super.key, required this.controller});

  @override
  State<ChatCommandScreen> createState() => _ChatCommandScreenState();
}

class _ChatCommandScreenState extends State<ChatCommandScreen> {
  final _cmdCtrl = TextEditingController();

  static const _suggestions = [
    "Prepare my daily plan using Gmail, Calendar and GitHub.",
    "Summarize today's important emails.",
    "Find my free time tomorrow.",
    "Check my GitHub pull requests.",
    "Send an email to Rahul about tomorrow's meeting.",
    "Create a GitHub issue about API rate limit retries.",
  ];

  @override
  void dispose() {
    _cmdCtrl.dispose();
    super.dispose();
  }

  Future<void> _send([String? override]) async {
    final text = (override ?? _cmdCtrl.text).trim();
    if (text.isEmpty) return;
    _cmdCtrl.clear();
    await widget.controller.executeCommand(text);
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.controller;
    return Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('AI Command Assistant', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
          const SizedBox(height: 4),
          Text(
            'Natural language → Multi-step plan → Backend permission check → Explicit approval for writes.',
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
          ),
          const SizedBox(height: 16),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: _suggestions
                .map((s) => ActionChip(label: Text(s), onPressed: c.busy ? null : () => _send(s)))
                .toList(),
          ),
          const SizedBox(height: 16),
          Expanded(
            child: ListView(
              children: [
                if (c.activeRun == null)
                  const EmptyStateCard(
                    icon: Icons.auto_awesome_outlined,
                    title: 'Ready for your command',
                    subtitle: 'Type a command below or select a suggestion. Sensitive actions like sending emails or creating issues always pause for your approval.',
                  )
                else ...[
                  if (c.activeApprovals.isNotEmpty) ...[
                    Text('Approval Required', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                    const SizedBox(height: 8),
                    ...c.activeApprovals.map(
                      (a) => ApprovalCard(
                        approval: a,
                        busy: c.busy,
                        onApprove: () => c.decideApproval(a, 'approve'),
                        onDeny: () => c.decideApproval(a, 'deny'),
                        onEdit: (updated) => c.editApproval(a, updated),
                      ),
                    ),
                  ],
                  ExecutionPlanCard(
                    run: c.activeRun!,
                    onRetryStep: (stepId) => c.retryStep(c.activeRun!.id, stepId),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _cmdCtrl,
                  onSubmitted: (_) => _send(),
                  decoration: const InputDecoration(
                    hintText: 'Ask KANNA… e.g. "Prepare my daily plan using Gmail, Calendar and GitHub."',
                    prefixIcon: Icon(Icons.auto_awesome),
                  ),
                ),
              ),
              const SizedBox(width: 10),
              FilledButton.icon(
                onPressed: c.busy ? null : _send,
                style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 18)),
                icon: c.busy
                    ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.send),
                label: const Text('Run'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
