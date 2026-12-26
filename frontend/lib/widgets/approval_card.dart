import 'package:flutter/material.dart';

import '../app/theme.dart';
import '../core/models.dart';
import 'status_badge.dart';

class ApprovalCard extends StatefulWidget {
  final ApprovalRequestModel approval;
  final bool busy;
  final VoidCallback onApprove;
  final VoidCallback onDeny;
  final void Function(Map<String, dynamic> updatedParams) onEdit;

  const ApprovalCard({
    super.key,
    required this.approval,
    required this.busy,
    required this.onApprove,
    required this.onDeny,
    required this.onEdit,
  });

  @override
  State<ApprovalCard> createState() => _ApprovalCardState();
}

class _ApprovalCardState extends State<ApprovalCard> {
  bool _editing = false;
  late Map<String, TextEditingController> _controllers;

  @override
  void initState() {
    super.initState();
    _initControllers();
  }

  @override
  void didUpdateWidget(covariant ApprovalCard oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.approval.actionHash != widget.approval.actionHash) {
      _disposeControllers();
      _initControllers();
      _editing = false;
    }
  }

  void _initControllers() {
    _controllers = {
      for (final entry in widget.approval.parameters.entries)
        entry.key: TextEditingController(text: entry.value?.toString() ?? ''),
    };
  }

  void _disposeControllers() {
    for (final c in _controllers.values) {
      c.dispose();
    }
  }

  @override
  void dispose() {
    _disposeControllers();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final a = widget.approval;
    final isPending = a.status == 'pending';
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(
          color: isPending ? KannaTheme.warning.withOpacity(0.7) : Theme.of(context).dividerColor,
          width: isPending ? 1.5 : 1,
        ),
      ),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.shield_outlined, color: KannaTheme.warning),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    a.actionName,
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                  ),
                ),
                StatusBadge(label: a.permissionCategory),
                const SizedBox(width: 8),
                StatusBadge(label: a.status),
              ],
            ),
            const SizedBox(height: 8),
            Text('Resource: ${a.affectedResource}', style: Theme.of(context).textTheme.bodySmall),
            Text('Tool: ${a.toolName}  •  Bound Hash: ${a.actionHash.substring(0, 12)}…',
                style: Theme.of(context).textTheme.bodySmall?.copyWith(fontFamily: 'monospace')),
            const Divider(height: 20),
            if (!_editing)
              ...a.parameters.entries.map(
                (entry) => Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        entry.key.toUpperCase(),
                        style: Theme.of(context).textTheme.labelSmall?.copyWith(fontWeight: FontWeight.w700),
                      ),
                      const SizedBox(height: 2),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: Theme.of(context).colorScheme.surfaceContainerHighest.withOpacity(0.45),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Text(entry.value?.toString() ?? ''),
                      ),
                    ],
                  ),
                ),
              )
            else
              ..._controllers.entries.map(
                (entry) => Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: TextField(
                    controller: entry.value,
                    maxLines: entry.key == 'body' ? 4 : 1,
                    decoration: InputDecoration(labelText: entry.key),
                  ),
                ),
              ),
            if (isPending) ...[
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  if (!_editing) ...[
                    FilledButton.icon(
                      onPressed: widget.busy ? null : widget.onApprove,
                      icon: const Icon(Icons.check_circle_outline),
                      label: const Text('Approve'),
                    ),
                    OutlinedButton.icon(
                      onPressed: widget.busy ? null : () => setState(() => _editing = true),
                      icon: const Icon(Icons.edit_outlined),
                      label: const Text('Edit'),
                    ),
                    TextButton.icon(
                      onPressed: widget.busy ? null : widget.onDeny,
                      icon: const Icon(Icons.cancel_outlined, color: KannaTheme.danger),
                      label: const Text('Cancel', style: TextStyle(color: KannaTheme.danger)),
                    ),
                  ] else ...[
                    FilledButton.icon(
                      onPressed: widget.busy
                          ? null
                          : () {
                              final updated = {
                                for (final e in _controllers.entries) e.key: e.value.text,
                              };
                              widget.onEdit(updated);
                              setState(() => _editing = false);
                            },
                      icon: const Icon(Icons.save_outlined),
                      label: const Text('Save & Re-Verify'),
                    ),
                    TextButton(
                      onPressed: () => setState(() => _editing = false),
                      child: const Text('Discard Changes'),
                    ),
                  ],
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}
