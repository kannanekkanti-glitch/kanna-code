import 'package:flutter/material.dart';

import '../app/theme.dart';
import '../state/kanna_controller.dart';
import '../widgets/status_badge.dart';

class DashboardScreen extends StatelessWidget {
  final KannaController controller;

  const DashboardScreen({super.key, required this.controller});

  @override
  Widget build(BuildContext context) {
    final d = controller.dashboard;
    final demoActive = d['demo_active'] == true;
    final quickCommands = List<String>.from(d['quick_commands'] ?? const []);
    final recentRuns = (d['recent_runs'] as List<dynamic>? ?? const []);

    return RefreshIndicator(
      onRefresh: controller.refreshAll,
      child: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          Wrap(
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 12,
            runSpacing: 8,
            children: [
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Welcome back, ${controller.user?.fullName ?? 'User'}',
                    style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Command Gmail, Google Calendar, GitHub, and MCP tools with strict permissions.',
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                          color: Theme.of(context).colorScheme.onSurfaceVariant,
                        ),
                  ),
                ],
              ),
              if (demoActive)
                const StatusBadge(label: 'DEMO MODE ACTIVE', color: KannaTheme.secondaryAccent),
            ],
          ),
          const SizedBox(height: 20),
          LayoutBuilder(
            builder: (context, constraints) {
              final cols = constraints.maxWidth >= 900 ? 4 : 2;
              return GridView.count(
                crossAxisCount: cols,
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                crossAxisSpacing: 12,
                mainAxisSpacing: 12,
                childAspectRatio: cols == 4 ? 1.8 : 1.5,
                children: [
                  _StatCard(
                    title: 'Connected Services',
                    value: '${d['connected_services_count'] ?? 0}',
                    icon: Icons.hub_outlined,
                    color: KannaTheme.seed,
                    onTap: () => controller.setNavIndex(3),
                  ),
                  _StatCard(
                    title: 'MCP Servers',
                    value: '${d['mcp_servers_connected'] ?? 0}/${d['mcp_servers_total'] ?? 0}',
                    icon: Icons.extension_outlined,
                    color: KannaTheme.secondaryAccent,
                    onTap: () => controller.setNavIndex(4),
                  ),
                  _StatCard(
                    title: 'Pending Approvals',
                    value: '${d['pending_approvals_count'] ?? 0}',
                    icon: Icons.shield_outlined,
                    color: KannaTheme.warning,
                    onTap: () => controller.setNavIndex(5),
                  ),
                  _StatCard(
                    title: 'Granted Scopes',
                    value: '${d['granted_permissions_count'] ?? 0}',
                    icon: Icons.verified_user_outlined,
                    color: KannaTheme.success,
                    onTap: () => controller.setNavIndex(5),
                  ),
                ],
              );
            },
          ),
          const SizedBox(height: 24),
          Text('Quick AI Commands', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: quickCommands
                .map(
                  (cmd) => ActionChip(
                    avatar: const Icon(Icons.auto_awesome, size: 16),
                    label: Text(cmd),
                    onPressed: controller.busy
                        ? null
                        : () async {
                            controller.setNavIndex(2);
                            await controller.executeCommand(cmd);
                          },
                  ),
                )
                .toList(),
          ),
          const SizedBox(height: 24),
          Text('Recent Automations', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 10),
          if (recentRuns.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(20),
                child: Text('No automations run yet. Try a quick command above or connect your services first.'),
              ),
            )
          else
            ...recentRuns.map((r) {
              final m = Map<String, dynamic>.from(r as Map);
              return Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  leading: const Icon(Icons.bolt),
                  title: Text(m['command']?.toString() ?? ''),
                  subtitle: Text((m['services_involved'] as List<dynamic>? ?? const []).join(', ')),
                  trailing: StatusBadge(label: m['status']?.toString() ?? ''),
                  onTap: () => controller.setNavIndex(6),
                ),
              );
            }),
        ],
      ),
    );
  }
}

class _StatCard extends StatelessWidget {
  final String title;
  final String value;
  final IconData icon;
  final Color color;
  final VoidCallback onTap;

  const _StatCard({
    required this.title,
    required this.value,
    required this.icon,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Icon(icon, color: color),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(value, style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
                  Text(title, style: Theme.of(context).textTheme.bodySmall),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
