import 'package:flutter/material.dart';

import '../app/theme.dart';
import '../core/models.dart';
import '../state/kanna_controller.dart';
import '../widgets/status_badge.dart';

class ConnectedServicesScreen extends StatelessWidget {
  final KannaController controller;

  const ConnectedServicesScreen({super.key, required this.controller});

  OAuthConnection? _find(String provider) {
    for (final c in controller.connections) {
      if (c.provider == provider) return c;
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final google = _find('google');
    final github = _find('github');

    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text('Connected Services', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
        const SizedBox(height: 6),
        Text(
          'Real OAuth 2.0 + PKCE with encrypted backend token storage. Demo Mode is clearly labelled and never fakes real authentication.',
          style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
              ),
        ),
        const SizedBox(height: 20),
        _ServiceCard(
          title: 'Google Workspace (Gmail & Calendar)',
          description: 'Search/summarize emails, create drafts, send approved emails, view events, find free time, and schedule meetings.',
          icon: Icons.mail_outline,
          connection: google,
          oauthConfigured: controller.googleOAuthConfigured,
          demoAllowed: controller.demoModeAllowed,
          busy: controller.busy,
          onConnectOAuth: (write) => controller.startOAuth('google', ['gmail', 'calendar'], writeScopes: write),
          onConnectDemo: () => controller.connectDemo('google', ['gmail', 'calendar'], writeScopes: true),
          onDisconnect: () => controller.disconnectProvider('google'),
        ),
        const SizedBox(height: 16),
        _ServiceCard(
          title: 'GitHub (App / OAuth)',
          description: 'View authorized repositories, inspect issues and pull requests, summarize activity, and create issues after approval.',
          icon: Icons.code,
          connection: github,
          oauthConfigured: controller.githubOAuthConfigured,
          demoAllowed: controller.demoModeAllowed,
          busy: controller.busy,
          onConnectOAuth: (write) => controller.startOAuth('github', ['github'], writeScopes: write),
          onConnectDemo: () => controller.connectDemo('github', ['github'], writeScopes: true),
          onDisconnect: () => controller.disconnectProvider('github'),
        ),
      ],
    );
  }
}

class _ServiceCard extends StatelessWidget {
  final String title;
  final String description;
  final IconData icon;
  final OAuthConnection? connection;
  final bool oauthConfigured;
  final bool demoAllowed;
  final bool busy;
  final void Function(bool includeWrite) onConnectOAuth;
  final VoidCallback onConnectDemo;
  final VoidCallback onDisconnect;

  const _ServiceCard({
    required this.title,
    required this.description,
    required this.icon,
    required this.connection,
    required this.oauthConfigured,
    required this.demoAllowed,
    required this.busy,
    required this.onConnectOAuth,
    required this.onConnectDemo,
    required this.onDisconnect,
  });

  @override
  Widget build(BuildContext context) {
    final isConnected = connection != null && connection!.status == 'connected';
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                CircleAvatar(child: Icon(icon)),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(title, style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                ),
                StatusBadge(label: connection?.status ?? 'disconnected'),
                if (connection?.isDemo == true) ...[
                  const SizedBox(width: 6),
                  const StatusBadge(label: 'DEMO', color: KannaTheme.secondaryAccent),
                ],
              ],
            ),
            const SizedBox(height: 10),
            Text(description),
            if (connection?.lastError != null) ...[
              const SizedBox(height: 8),
              Text('Error: ${connection!.lastError}', style: const TextStyle(color: KannaTheme.danger)),
            ],
            if (isConnected) ...[
              const SizedBox(height: 10),
              Text('Account: ${connection!.accountLabel ?? connection!.accountEmail ?? 'Connected'}',
                  style: Theme.of(context).textTheme.bodySmall),
              const SizedBox(height: 6),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: connection!.grantedScopes
                    .map((s) => Chip(label: Text(s.split('/').last, style: const TextStyle(fontSize: 11))))
                    .toList(),
              ),
            ],
            const SizedBox(height: 16),
            Wrap(
              spacing: 10,
              runSpacing: 8,
              children: [
                FilledButton.icon(
                  onPressed: busy || !oauthConfigured ? null : () => onConnectOAuth(false),
                  icon: const Icon(Icons.lock_open),
                  label: Text(isConnected ? 'Reconnect (Read)' : 'Connect OAuth (Read)'),
                ),
                OutlinedButton.icon(
                  onPressed: busy || !oauthConfigured ? null : () => onConnectOAuth(true),
                  icon: const Icon(Icons.add_moderator),
                  label: const Text('Request Write Scopes'),
                ),
                if (demoAllowed)
                  OutlinedButton.icon(
                    onPressed: busy ? null : onConnectDemo,
                    icon: const Icon(Icons.science_outlined),
                    label: const Text('Connect Demo Mode'),
                  ),
                if (isConnected)
                  TextButton.icon(
                    onPressed: busy ? null : onDisconnect,
                    icon: const Icon(Icons.link_off, color: KannaTheme.danger),
                    label: const Text('Disconnect & Revoke', style: TextStyle(color: KannaTheme.danger)),
                  ),
              ],
            ),
            if (!oauthConfigured) ...[
              const SizedBox(height: 8),
              Text(
                'Real OAuth credentials are not set in backend/.env. See README.md for Google Cloud & GitHub App setup.',
                style: Theme.of(context).textTheme.bodySmall?.copyWith(color: KannaTheme.warning),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
