import 'package:flutter/material.dart';

import '../state/kanna_controller.dart';
import '../widgets/approval_card.dart';
import '../widgets/empty_error_views.dart';
import '../widgets/status_badge.dart';

class PermissionApprovalScreen extends StatelessWidget {
  final KannaController controller;

  const PermissionApprovalScreen({super.key, required this.controller});

  @override
  Widget build(BuildContext context) {
    final c = controller;
    final pending = c.approvals.where((a) => a.status == 'pending').toList();

    return DefaultTabController(
      length: 3,
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(24, 24, 24, 8),
            child: Align(
              alignment: Alignment.centerLeft,
              child: Text('Permissions & Approvals', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
            ),
          ),
          const TabBar(
            tabs: [
              Tab(text: 'Pending Approvals'),
              Tab(text: 'Permission Matrix'),
              Tab(text: 'Audit Log'),
            ],
          ),
          Expanded(
            child: TabBarView(
              children: [
                ListView(
                  padding: const EdgeInsets.all(24),
                  children: pending.isEmpty
                      ? const [
                          EmptyStateCard(
                            icon: Icons.verified_user_outlined,
                            title: 'No pending approvals',
                            subtitle: 'Every WRITE and DESTRUCTIVE action appears here with an exact preview and SHA-256 hash before executing.',
                          ),
                        ]
                      : pending
                          .map(
                            (a) => ApprovalCard(
                              approval: a,
                              busy: c.busy,
                              onApprove: () => c.decideApproval(a, 'approve'),
                              onDeny: () => c.decideApproval(a, 'deny'),
                              onEdit: (params) => c.editApproval(a, params),
                            ),
                          )
                          .toList(),
                ),
                ListView(
                  padding: const EdgeInsets.all(24),
                  children: c.permissionGrants
                      .map(
                        (g) => Card(
                          margin: const EdgeInsets.only(bottom: 10),
                          child: ListTile(
                            leading: StatusBadge(label: g.category),
                            title: Text(g.service.toUpperCase(), style: const TextStyle(fontWeight: FontWeight.w700)),
                            subtitle: Text(
                              g.category == 'DESTRUCTIVE'
                                  ? 'Always requires explicit approval'
                                  : (g.requireApproval ? 'Requires per-action approval' : 'Automatic when granted'),
                            ),
                            trailing: Switch(
                              value: g.granted,
                              onChanged: (v) => c.updatePermissionGrant(
                                g.service,
                                g.category,
                                v,
                                g.category == 'READ' ? g.requireApproval : true,
                              ),
                            ),
                          ),
                        ),
                      )
                      .toList(),
                ),
                ListView(
                  padding: const EdgeInsets.all(24),
                  children: c.auditLogs
                      .map(
                        (log) => Card(
                          margin: const EdgeInsets.only(bottom: 8),
                          child: ListTile(
                            dense: true,
                            title: Text(log.eventType, style: const TextStyle(fontWeight: FontWeight.w600)),
                            subtitle: Text(
                              '${log.service ?? 'system'} ${log.toolName != null ? '• ${log.toolName}' : ''}\n${log.createdAt}',
                            ),
                            trailing: log.decision != null ? StatusBadge(label: log.decision!) : null,
                          ),
                        ),
                      )
                      .toList(),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
