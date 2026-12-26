import 'dart:convert';

import 'package:flutter/material.dart';

import '../app/theme.dart';
import '../state/kanna_controller.dart';
import '../widgets/empty_error_views.dart';
import '../widgets/status_badge.dart';

class MCPManagerScreen extends StatefulWidget {
  final KannaController controller;

  const MCPManagerScreen({super.key, required this.controller});

  @override
  State<MCPManagerScreen> createState() => _MCPManagerScreenState();
}

class _MCPManagerScreenState extends State<MCPManagerScreen> {
  void _showAddServerDialog() {
    final nameCtrl = TextEditingController();
    final descCtrl = TextEditingController();
    final urlCtrl = TextEditingController();
    final cmdCtrl = TextEditingController();
    final argsCtrl = TextEditingController();
    String transport = 'streamable_http';
    String defaultPerm = 'READ';
    bool trusted = false;
    bool stdioConsent = false;

    showDialog<void>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: const Text('Add MCP Server'),
          content: SingleChildScrollView(
            child: SizedBox(
              width: 440,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Server Name')),
                  const SizedBox(height: 10),
                  TextField(controller: descCtrl, decoration: const InputDecoration(labelText: 'Description')),
                  const SizedBox(height: 10),
                  DropdownButtonFormField<String>(
                    value: transport,
                    decoration: const InputDecoration(labelText: 'Transport'),
                    items: const [
                      DropdownMenuItem(value: 'streamable_http', child: Text('Streamable HTTP (Remote)')),
                      DropdownMenuItem(value: 'stdio', child: Text('Local stdio (Requires Consent)')),
                    ],
                    onChanged: (v) => setDialogState(() => transport = v ?? 'streamable_http'),
                  ),
                  const SizedBox(height: 10),
                  if (transport == 'streamable_http')
                    TextField(
                      controller: urlCtrl,
                      decoration: const InputDecoration(
                        labelText: 'Endpoint URL (HTTPS)',
                        hintText: 'https://mcp.example.com/mcp',
                      ),
                    )
                  else ...[
                    TextField(
                      controller: cmdCtrl,
                      decoration: const InputDecoration(
                        labelText: 'Executable Command',
                        hintText: 'python',
                      ),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: argsCtrl,
                      decoration: const InputDecoration(
                        labelText: 'Arguments (space-separated)',
                        hintText: '-m app.mcp_servers.kanna_builtin_mcp',
                      ),
                    ),
                  ],
                  const SizedBox(height: 10),
                  DropdownButtonFormField<String>(
                    value: defaultPerm,
                    decoration: const InputDecoration(labelText: 'Default Tool Permission'),
                    items: const [
                      DropdownMenuItem(value: 'READ', child: Text('READ')),
                      DropdownMenuItem(value: 'WRITE', child: Text('WRITE')),
                      DropdownMenuItem(value: 'DESTRUCTIVE', child: Text('DESTRUCTIVE')),
                    ],
                    onChanged: (v) => setDialogState(() => defaultPerm = v ?? 'READ'),
                  ),
                  const SizedBox(height: 10),
                  CheckboxListTile(
                    value: trusted,
                    contentPadding: EdgeInsets.zero,
                    title: const Text('I trust this MCP server'),
                    subtitle: const Text('Unknown servers remain blocked until trusted.'),
                    onChanged: (v) => setDialogState(() => trusted = v ?? false),
                  ),
                  if (transport == 'stdio')
                    CheckboxListTile(
                      value: stdioConsent,
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Allow local command execution'),
                      subtitle: const Text('Explicit consent required before launching stdio processes.'),
                      onChanged: (v) => setDialogState(() => stdioConsent = v ?? false),
                    ),
                ],
              ),
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            FilledButton(
              onPressed: () async {
                final payload = <String, dynamic>{
                  'name': nameCtrl.text.trim(),
                  'description': descCtrl.text.trim(),
                  'transport': transport,
                  'default_permission': defaultPerm,
                  'trusted_by_user': trusted,
                  'stdio_execution_consent': stdioConsent,
                  if (transport == 'streamable_http') 'endpoint_url': urlCtrl.text.trim(),
                  if (transport == 'stdio') ...{
                    'command': cmdCtrl.text.trim(),
                    'args': argsCtrl.text.trim().split(' ').where((e) => e.isNotEmpty).toList(),
                  },
                };
                Navigator.pop(ctx);
                await widget.controller.addMCPServer(payload);
              },
              child: const Text('Add Server'),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.controller;
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('MCP Server Manager', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
                  const SizedBox(height: 4),
                  Text(
                    'Official MCP SDK • Streamable HTTP & local stdio • SSRF-guarded • Explicit trust required.',
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                          color: Theme.of(context).colorScheme.onSurfaceVariant,
                        ),
                  ),
                ],
              ),
            ),
            FilledButton.icon(
              onPressed: _showAddServerDialog,
              icon: const Icon(Icons.add),
              label: const Text('Add MCP Server'),
            ),
          ],
        ),
        const SizedBox(height: 20),
        if (c.mcpServers.isEmpty)
          EmptyStateCard(
            icon: Icons.extension_outlined,
            title: 'No MCP servers configured',
            subtitle: 'Add a Streamable HTTP MCP server or KANNA’s built-in local stdio server (python -m app.mcp_servers.kanna_builtin_mcp).',
            action: FilledButton.icon(
              onPressed: _showAddServerDialog,
              icon: const Icon(Icons.add),
              label: const Text('Register First Server'),
            ),
          )
        else
          ...c.mcpServers.map(
            (s) => Card(
              margin: const EdgeInsets.only(bottom: 16),
              child: Padding(
                padding: const EdgeInsets.all(18),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(s.name, style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                              Text(
                                s.transport == 'streamable_http'
                                    ? (s.endpointUrl ?? '')
                                    : '${s.command ?? ''} ${s.args.join(' ')}',
                                style: Theme.of(context).textTheme.bodySmall?.copyWith(fontFamily: 'monospace'),
                              ),
                            ],
                          ),
                        ),
                        StatusBadge(label: s.status),
                        const SizedBox(width: 8),
                        StatusBadge(label: s.trustedByUser ? 'TRUSTED' : 'UNTRUSTED', color: s.trustedByUser ? KannaTheme.success : KannaTheme.warning),
                      ],
                    ),
                    if (s.protocolVersion != null) ...[
                      const SizedBox(height: 6),
                      Text('Protocol: ${s.protocolVersion}  •  Tools: ${s.tools.length}',
                          style: Theme.of(context).textTheme.bodySmall),
                    ],
                    if (s.lastError != null) ...[
                      const SizedBox(height: 8),
                      Text('Error: ${s.lastError}', style: const TextStyle(color: KannaTheme.danger)),
                    ],
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        FilledButton.icon(
                          onPressed: c.busy ? null : () => c.connectMCPServer(s.id),
                          icon: const Icon(Icons.power),
                          label: Text(s.status == 'connected' ? 'Rediscover Tools' : 'Connect'),
                        ),
                        if (s.status == 'connected')
                          OutlinedButton.icon(
                            onPressed: c.busy ? null : () => c.disconnectMCPServer(s.id),
                            icon: const Icon(Icons.power_off),
                            label: const Text('Disconnect'),
                          ),
                        if (!s.trustedByUser)
                          OutlinedButton.icon(
                            onPressed: c.busy ? null : () => c.updateMCPServer(s.id, {'trusted_by_user': true}),
                            icon: const Icon(Icons.verified_user_outlined),
                            label: const Text('Trust Server'),
                          ),
                        TextButton.icon(
                          onPressed: c.busy ? null : () => c.deleteMCPServer(s.id),
                          icon: const Icon(Icons.delete_outline, color: KannaTheme.danger),
                          label: const Text('Remove', style: TextStyle(color: KannaTheme.danger)),
                        ),
                      ],
                    ),
                    if (s.tools.isNotEmpty) ...[
                      const Divider(height: 24),
                      Text('Discovered Tools', style: Theme.of(context).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
                      const SizedBox(height: 8),
                      ...s.tools.map(
                        (t) => ExpansionTile(
                          tilePadding: EdgeInsets.zero,
                          title: Text(t.name, style: const TextStyle(fontWeight: FontWeight.w600)),
                          subtitle: Text(t.description),
                          trailing: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              StatusBadge(label: t.permissionCategory),
                              const SizedBox(width: 8),
                              Switch(
                                value: t.enabled,
                                onChanged: (v) => c.updateMCPTool(s.id, t.id, {'enabled': v}),
                              ),
                            ],
                          ),
                          children: [
                            Container(
                              width: double.infinity,
                              padding: const EdgeInsets.all(12),
                              margin: const EdgeInsets.only(bottom: 10),
                              decoration: BoxDecoration(
                                color: Theme.of(context).colorScheme.surfaceContainerHighest.withOpacity(0.5),
                                borderRadius: BorderRadius.circular(10),
                              ),
                              child: SelectableText(
                                const JsonEncoder.withIndent('  ').convert(t.inputSchema),
                                style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
      ],
    );
  }
}
