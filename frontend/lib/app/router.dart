import 'package:flutter/material.dart';

import '../screens/automation_history_screen.dart';
import '../screens/chat_command_screen.dart';
import '../screens/connected_services_screen.dart';
import '../screens/dashboard_screen.dart';
import '../screens/mcp_manager_screen.dart';
import '../screens/permission_approval_screen.dart';
import '../screens/settings_screen.dart';
import '../screens/welcome_login_screen.dart';
import '../state/kanna_controller.dart';
import '../widgets/kanna_logo.dart';

class KannaRootShell extends StatelessWidget {
  final KannaController controller;

  const KannaRootShell({super.key, required this.controller});

  @override
  Widget build(BuildContext context) {
    if (controller.loading) {
      return const Scaffold(
        body: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              KannaLogo(size: 56),
              SizedBox(height: 16),
              CircularProgressIndicator(),
            ],
          ),
        ),
      );
    }

    if (controller.user == null) {
      return WelcomeLoginScreen(controller: controller);
    }

    final screens = [
      DashboardScreen(controller: controller),
      ChatCommandScreen(controller: controller),
      ConnectedServicesScreen(controller: controller),
      MCPManagerScreen(controller: controller),
      PermissionApprovalScreen(controller: controller),
      AutomationHistoryScreen(controller: controller),
      SettingsScreen(controller: controller),
    ];

    final pending = controller.pendingApprovalsCount;
    final destinations = [
      const NavigationDestination(icon: Icon(Icons.dashboard_outlined), selectedIcon: Icon(Icons.dashboard), label: 'Dashboard'),
      const NavigationDestination(icon: Icon(Icons.auto_awesome_outlined), selectedIcon: Icon(Icons.auto_awesome), label: 'Assistant'),
      const NavigationDestination(icon: Icon(Icons.hub_outlined), selectedIcon: Icon(Icons.hub), label: 'Services'),
      const NavigationDestination(icon: Icon(Icons.extension_outlined), selectedIcon: Icon(Icons.extension), label: 'MCP'),
      NavigationDestination(
        icon: Badge(isLabelVisible: pending > 0, label: Text('$pending'), child: const Icon(Icons.shield_outlined)),
        selectedIcon: Badge(isLabelVisible: pending > 0, label: Text('$pending'), child: const Icon(Icons.shield)),
        label: 'Approvals',
      ),
      const NavigationDestination(icon: Icon(Icons.history_outlined), selectedIcon: Icon(Icons.history), label: 'History'),
      const NavigationDestination(icon: Icon(Icons.settings_outlined), selectedIcon: Icon(Icons.settings), label: 'Settings'),
    ];

    return LayoutBuilder(
      builder: (context, constraints) {
        final isWide = constraints.maxWidth >= 900;
        return Scaffold(
          appBar: isWide
              ? null
              : AppBar(
                  title: const Row(
                    children: [
                      KannaLogo(size: 28),
                      SizedBox(width: 10),
                      Text('KANNA', style: TextStyle(fontWeight: FontWeight.w700, letterSpacing: 1.2)),
                    ],
                  ),
                  actions: [
                    IconButton(
                      tooltip: 'Refresh data',
                      onPressed: controller.busy ? null : controller.refreshAll,
                      icon: const Icon(Icons.refresh),
                    ),
                  ],
                ),
          body: Row(
            children: [
              if (isWide)
                NavigationRail(
                  selectedIndex: controller.selectedNavIndex,
                  onDestinationSelected: controller.setNavIndex,
                  extended: constraints.maxWidth >= 1220,
                  leading: const Padding(
                    padding: EdgeInsets.symmetric(vertical: 20),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        KannaLogo(size: 36),
                        SizedBox(width: 8),
                      ],
                    ),
                  ),
                  trailing: Expanded(
                    child: Align(
                      alignment: Alignment.bottomCenter,
                      child: Padding(
                        padding: const EdgeInsets.only(bottom: 16),
                        child: IconButton(
                          tooltip: 'Refresh all',
                          onPressed: controller.busy ? null : controller.refreshAll,
                          icon: const Icon(Icons.refresh),
                        ),
                      ),
                    ),
                  ),
                  destinations: destinations
                      .map((d) => NavigationRailDestination(
                            icon: d.icon,
                            selectedIcon: d.selectedIcon,
                            label: Text(d.label),
                          ))
                      .toList(),
                ),
              if (isWide) const VerticalDivider(width: 1),
              Expanded(
                child: Column(
                  children: [
                    if (controller.errorMessage != null)
                      MaterialBanner(
                        backgroundColor: Theme.of(context).colorScheme.errorContainer,
                        content: Text(controller.errorMessage!),
                        actions: [
                          TextButton(
                            onPressed: () {
                              controller.clearMessages();
                              controller.notifyListeners();
                            },
                            child: const Text('Dismiss'),
                          ),
                        ],
                      ),
                    if (controller.noticeMessage != null)
                      MaterialBanner(
                        backgroundColor: Theme.of(context).colorScheme.primaryContainer,
                        content: Text(controller.noticeMessage!),
                        actions: [
                          TextButton(
                            onPressed: () {
                              controller.clearMessages();
                              controller.notifyListeners();
                            },
                            child: const Text('OK'),
                          ),
                        ],
                      ),
                    Expanded(
                      child: AnimatedSwitcher(
                        duration: const Duration(milliseconds: 220),
                        child: KeyedSubtree(
                          key: ValueKey<int>(controller.selectedNavIndex),
                          child: screens[controller.selectedNavIndex],
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          bottomNavigationBar: isWide
              ? null
              : NavigationBar(
                  selectedIndex: controller.selectedNavIndex.clamp(0, 4),
                  onDestinationSelected: (idx) => controller.setNavIndex(idx),
                  destinations: destinations.take(5).toList(),
                ),
        );
      },
    );
  }
}
