import 'package:flutter/material.dart';

import '../app/theme.dart';
import '../core/config.dart';
import '../state/kanna_controller.dart';

class SettingsScreen extends StatelessWidget {
  final KannaController controller;

  const SettingsScreen({super.key, required this.controller});

  void _showAddScheduleDialog(BuildContext context) {
    final nameCtrl = TextEditingController();
    final cmdCtrl = TextEditingController(text: 'Prepare my daily plan using Gmail, Calendar and GitHub.');
    final cronCtrl = TextEditingController(text: '0 8 * * 1-5');
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('New Scheduled Workflow (Phase 4)'),
        content: SizedBox(
          width: 400,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Workflow Name')),
              const SizedBox(height: 10),
              TextField(controller: cmdCtrl, decoration: const InputDecoration(labelText: 'Command')),
              const SizedBox(height: 10),
              TextField(controller: cronCtrl, decoration: const InputDecoration(labelText: 'Cron Expression')),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(
            onPressed: () async {
              Navigator.pop(ctx);
              await controller.createSchedule(nameCtrl.text.trim(), cmdCtrl.text.trim(), cronCtrl.text.trim());
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = controller;
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text('Settings', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
        const SizedBox(height: 20),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Appearance', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                const SizedBox(height: 12),
                SegmentedButton<ThemeMode>(
                  segments: const [
                    ButtonSegment(value: ThemeMode.system, label: Text('System'), icon: Icon(Icons.brightness_auto)),
                    ButtonSegment(value: ThemeMode.light, label: Text('Light'), icon: Icon(Icons.light_mode)),
                    ButtonSegment(value: ThemeMode.dark, label: Text('Dark'), icon: Icon(Icons.dark_mode)),
                  ],
                  selected: {c.themeMode},
                  onSelectionChanged: (s) => c.setThemeMode(s.first),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Backend & AI Engine', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                const SizedBox(height: 8),
                Text('API URL: ${KannaConfig.apiBaseUrl}'),
                Text('LLM Provider: ${c.llmProvider} (${c.llmConfigured ? 'Configured' : 'Deterministic fallback'})'),
                Text('Account: ${c.user?.email ?? ''}'),
                Text('Demo Mode Allowed: ${c.demoModeAllowed ? 'Yes' : 'No'}'),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text('Scheduled Workflows (Phase 4 Ready)',
                          style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                    ),
                    OutlinedButton.icon(
                      onPressed: () => _showAddScheduleDialog(context),
                      icon: const Icon(Icons.schedule),
                      label: const Text('Add'),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                if (c.schedules.isEmpty)
                  const Text('No recurring workflows saved yet. Voice, notifications, and cron execution are architected for Phase 4.')
                else
                  ...c.schedules.map(
                    (wf) => ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(wf['name']?.toString() ?? ''),
                      subtitle: Text('${wf['cron_expression']} • ${wf['command']}'),
                      trailing: IconButton(
                        icon: const Icon(Icons.delete_outline, color: KannaTheme.danger),
                        onPressed: () => c.deleteSchedule(wf['id'].toString()),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 20),
        Align(
          alignment: Alignment.centerLeft,
          child: FilledButton.tonalIcon(
            onPressed: c.logout,
            icon: const Icon(Icons.logout, color: KannaTheme.danger),
            label: const Text('Sign Out', style: TextStyle(color: KannaTheme.danger)),
          ),
        ),
      ],
    );
  }
}
