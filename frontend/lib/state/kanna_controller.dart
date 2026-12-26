import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../core/api_client.dart';
import '../core/models.dart';
import '../core/oauth_launcher.dart';
import '../core/secure_storage.dart';

class KannaController extends ChangeNotifier {
  final KannaApiClient api = KannaApiClient();
  final SecureTokenStorage _storage = SecureTokenStorage();

  bool loading = true;
  bool busy = false;
  String? errorMessage;
  String? noticeMessage;

  UserProfile? user;
  ThemeMode themeMode = ThemeMode.system;
  int selectedNavIndex = 0;

  bool googleOAuthConfigured = false;
  bool githubOAuthConfigured = false;
  bool demoModeAllowed = true;
  String llmProvider = 'deterministic';
  bool llmConfigured = false;

  Map<String, dynamic> dashboard = const {};
  List<OAuthConnection> connections = const [];
  List<MCPServerModel> mcpServers = const [];
  List<PermissionGrantModel> permissionGrants = const [];
  List<ApprovalRequestModel> approvals = const [];
  List<AutomationRunModel> runs = const [];
  List<AuditLogModel> auditLogs = const [];
  List<Map<String, dynamic>> schedules = const [];

  AutomationRunModel? activeRun;
  List<ApprovalRequestModel> activeApprovals = const [];

  KannaController() {
    api.onRefreshRequired = _tryRefreshToken;
  }

  int get pendingApprovalsCount =>
      approvals.where((a) => a.status == 'pending').length;

  Future<void> bootstrap() async {
    loading = true;
    notifyListeners();
    try {
      final prefs = await SharedPreferences.getInstance();
      final savedTheme = prefs.getString('kanna_theme_mode') ?? 'system';
      themeMode = _parseThemeMode(savedTheme);

      final access = await _storage.readAccessToken();
      final refresh = await _storage.readRefreshToken();
      if (access != null && refresh != null) {
        api.accessToken = access;
        api.refreshToken = refresh;
        final me = await api.request('GET', '/api/auth/me') as Map<String, dynamic>;
        user = UserProfile.fromJson(me);
        await refreshAll();
      }
    } catch (_) {
      user = null;
      await _storage.clear();
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  ThemeMode _parseThemeMode(String value) {
    switch (value) {
      case 'light':
        return ThemeMode.light;
      case 'dark':
        return ThemeMode.dark;
      default:
        return ThemeMode.system;
    }
  }

  Future<void> setThemeMode(ThemeMode mode) async {
    themeMode = mode;
    final key = mode == ThemeMode.light
        ? 'light'
        : mode == ThemeMode.dark
            ? 'dark'
            : 'system';
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('kanna_theme_mode', key);
    if (user != null) {
      try {
        await api.request('PATCH', '/api/settings', body: {'theme_preference': key});
      } catch (_) {}
    }
    notifyListeners();
  }

  void setNavIndex(int idx) {
    selectedNavIndex = idx;
    clearMessages();
    notifyListeners();
  }

  void clearMessages() {
    errorMessage = null;
    noticeMessage = null;
  }

  void dismissMessages() {
    clearMessages();
    notifyListeners();
  }

  Future<bool> _tryRefreshToken() async {
    final rt = api.refreshToken;
    if (rt == null || rt.isEmpty) return false;
    try {
      final resp = await api.request(
        'POST',
        '/api/auth/refresh',
        body: {'refresh_token': rt},
        retryAuth: false,
      ) as Map<String, dynamic>;
      await _applyAuthResponse(resp);
      return true;
    } catch (_) {
      user = null;
      await _storage.clear();
      notifyListeners();
      return false;
    }
  }

  Future<void> _applyAuthResponse(Map<String, dynamic> resp) async {
    final access = resp['access_token']?.toString() ?? '';
    final refresh = resp['refresh_token']?.toString() ?? '';
    api.accessToken = access;
    api.refreshToken = refresh;
    await _storage.saveTokens(access, refresh);
    user = UserProfile.fromJson(Map<String, dynamic>.from(resp['user'] as Map));
  }

  Future<bool> login(String email, String password) async {
    return _runBusy(() async {
      final resp = await api.request('POST', '/api/auth/login', body: {
        'email': email.trim(),
        'password': password,
        'device_name': 'kanna-flutter',
      }) as Map<String, dynamic>;
      await _applyAuthResponse(resp);
      await refreshAll();
      return true;
    }, fallback: false);
  }

  Future<bool> register(String name, String email, String password) async {
    return _runBusy(() async {
      final resp = await api.request('POST', '/api/auth/register', body: {
        'full_name': name.trim(),
        'email': email.trim(),
        'password': password,
        'device_name': 'kanna-flutter',
      }) as Map<String, dynamic>;
      await _applyAuthResponse(resp);
      await refreshAll();
      return true;
    }, fallback: false);
  }

  Future<void> logout() async {
    final rt = api.refreshToken;
    if (rt != null && rt.isNotEmpty) {
      try {
        await api.request('POST', '/api/auth/logout', body: {'refresh_token': rt});
      } catch (_) {}
    }
    api.accessToken = null;
    api.refreshToken = null;
    user = null;
    activeRun = null;
    activeApprovals = const [];
    selectedNavIndex = 0;
    await _storage.clear();
    notifyListeners();
  }

  Future<void> refreshAll() async {
    if (user == null) return;
    await Future.wait([
      fetchDashboard(),
      fetchOAuthStatus(),
      fetchMCPServers(),
      fetchPermissions(),
      fetchRuns(),
      fetchSchedules(),
    ]);
    notifyListeners();
  }

  Future<void> fetchDashboard() async {
    final data = await api.request('GET', '/api/services/dashboard') as Map<String, dynamic>;
    dashboard = data;
  }

  Future<void> fetchOAuthStatus() async {
    final data = await api.request('GET', '/api/oauth/status') as Map<String, dynamic>;
    googleOAuthConfigured = data['google_oauth_configured'] == true;
    githubOAuthConfigured = data['github_oauth_configured'] == true;
    demoModeAllowed = data['demo_mode_allowed'] == true;
    llmProvider = data['llm_provider']?.toString() ?? 'deterministic';
    llmConfigured = data['llm_configured'] == true;
    connections = (data['connections'] as List<dynamic>? ?? const [])
        .map((e) => OAuthConnection.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();
  }

  Future<void> fetchMCPServers() async {
    final data = await api.request('GET', '/api/mcp/servers') as List<dynamic>;
    mcpServers = data
        .map((e) => MCPServerModel.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();
  }

  Future<void> fetchPermissions() async {
    final grantsData = await api.request('GET', '/api/permissions/grants') as List<dynamic>;
    final approvalsData = await api.request('GET', '/api/permissions/approvals') as List<dynamic>;
    final auditData = await api.request('GET', '/api/permissions/audit') as List<dynamic>;
    permissionGrants = grantsData
        .map((e) => PermissionGrantModel.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();
    approvals = approvalsData
        .map((e) => ApprovalRequestModel.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();
    auditLogs = auditData
        .map((e) => AuditLogModel.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();
  }

  Future<void> fetchRuns() async {
    final data = await api.request('GET', '/api/assistant/runs') as List<dynamic>;
    runs = data
        .map((e) => AutomationRunModel.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();
  }

  Future<void> fetchSchedules() async {
    final data = await api.request('GET', '/api/settings/schedules') as List<dynamic>;
    schedules = data.map((e) => Map<String, dynamic>.from(e as Map)).toList();
  }

  Future<void> startOAuth(String provider, List<String> services, {bool writeScopes = false}) async {
    await _runBusy(() async {
      final resp = await api.request('POST', '/api/oauth/start/$provider', body: {
        'services': services,
        'include_write_scopes': writeScopes,
      }) as Map<String, dynamic>;
      final url = resp['authorization_url']?.toString() ?? '';
      final launched = await OAuthLauncher.launchAuthorizationUrl(url);
      noticeMessage = launched
          ? 'Opened official $provider authorization page in browser.'
          : 'Authorization URL ready: $url';
    });
  }

  Future<void> connectDemo(String provider, List<String> services, {bool writeScopes = true}) async {
    await _runBusy(() async {
      await api.request('POST', '/api/oauth/demo-connect', body: {
        'provider': provider,
        'services': services,
        'include_write_scopes': writeScopes,
      });
      await refreshAll();
      noticeMessage = 'Connected DEMO $provider account (simulated data only).';
    });
  }

  Future<void> disconnectProvider(String provider) async {
    await _runBusy(() async {
      await api.request('DELETE', '/api/oauth/disconnect/$provider');
      await refreshAll();
      noticeMessage = 'Disconnected $provider and revoked stored permissions.';
    });
  }

  Future<void> executeCommand(String command, {Map<String, dynamic>? context}) async {
    await _runBusy(() async {
      final resp = await api.request('POST', '/api/assistant/command', body: {
        'command': command,
        'context': context ?? const {},
      }) as Map<String, dynamic>;
      activeRun = AutomationRunModel.fromJson(Map<String, dynamic>.from(resp['run'] as Map));
      activeApprovals = (resp['pending_approvals'] as List<dynamic>? ?? const [])
          .map((e) => ApprovalRequestModel.fromJson(Map<String, dynamic>.from(e as Map)))
          .toList();
      await Future.wait([fetchDashboard(), fetchRuns(), fetchPermissions()]);
    });
  }

  Future<void> decideApproval(ApprovalRequestModel approval, String decision, {String? note}) async {
    await _runBusy(() async {
      final resp = await api.request('POST', '/api/permissions/approvals/${approval.id}/decide', body: {
        'decision': decision,
        'expected_action_hash': approval.actionHash,
        if (note != null && note.isNotEmpty) 'note': note,
      }) as Map<String, dynamic>;
      if (resp['execution_error'] != null) {
        errorMessage = resp['execution_error'].toString();
      } else {
        noticeMessage = decision == 'approve'
            ? 'Action approved and executed safely.'
            : 'Action denied and blocked by policy.';
      }
      await refreshAll();
      if (activeRun != null) {
        final refreshedRun = await api.request('GET', '/api/assistant/runs/${activeRun!.id}') as Map<String, dynamic>;
        activeRun = AutomationRunModel.fromJson(refreshedRun);
        activeApprovals = approvals
            .where((a) => a.runId == activeRun!.id && a.status == 'pending')
            .toList();
      }
    });
  }

  Future<void> editApproval(ApprovalRequestModel approval, Map<String, dynamic> newParams) async {
    await _runBusy(() async {
      final resp = await api.request('PATCH', '/api/permissions/approvals/${approval.id}/edit', body: {
        'parameters': newParams,
        'note': 'Edited in approval preview; fresh approval required.',
      }) as Map<String, dynamic>;
      final updated = ApprovalRequestModel.fromJson(resp);
      activeApprovals = activeApprovals.map((a) => a.id == updated.id ? updated : a).toList();
      await fetchPermissions();
      noticeMessage = 'Action updated. New parameter hash requires fresh approval.';
    });
  }

  Future<void> updatePermissionGrant(String service, String category, bool granted, bool requireApproval) async {
    await _runBusy(() async {
      await api.request('PUT', '/api/permissions/grants', body: {
        'service': service,
        'category': category,
        'granted': granted,
        'require_approval': requireApproval,
      });
      await fetchPermissions();
      await fetchDashboard();
    });
  }

  Future<void> addMCPServer(Map<String, dynamic> payload) async {
    await _runBusy(() async {
      await api.request('POST', '/api/mcp/servers', body: payload);
      await fetchMCPServers();
      await fetchDashboard();
      noticeMessage = 'MCP server registered.';
    });
  }

  Future<void> updateMCPServer(String serverId, Map<String, dynamic> payload) async {
    await _runBusy(() async {
      await api.request('PATCH', '/api/mcp/servers/$serverId', body: payload);
      await fetchMCPServers();
    });
  }

  Future<void> connectMCPServer(String serverId) async {
    await _runBusy(() async {
      await api.request('POST', '/api/mcp/servers/$serverId/connect');
      await fetchMCPServers();
      await fetchDashboard();
      noticeMessage = 'Connected to MCP server and discovered tools.';
    });
  }

  Future<void> disconnectMCPServer(String serverId) async {
    await _runBusy(() async {
      await api.request('POST', '/api/mcp/servers/$serverId/disconnect');
      await fetchMCPServers();
      await fetchDashboard();
    });
  }

  Future<void> deleteMCPServer(String serverId) async {
    await _runBusy(() async {
      await api.request('DELETE', '/api/mcp/servers/$serverId');
      await fetchMCPServers();
      await fetchDashboard();
    });
  }

  Future<void> updateMCPTool(String serverId, String toolId, Map<String, dynamic> payload) async {
    await _runBusy(() async {
      await api.request('PATCH', '/api/mcp/servers/$serverId/tools/$toolId', body: payload);
      await fetchMCPServers();
    });
  }

  Future<void> retryStep(String runId, String stepId) async {
    await _runBusy(() async {
      await api.request('POST', '/api/assistant/runs/$runId/steps/$stepId/retry');
      await fetchRuns();
      noticeMessage = 'Safe retry completed.';
    });
  }

  Future<void> cancelRun(String runId) async {
    await _runBusy(() async {
      await api.request('POST', '/api/assistant/runs/$runId/cancel');
      await fetchRuns();
      noticeMessage = 'Run cancelled.';
    });
  }

  Future<void> createSchedule(String name, String command, String cronExpr) async {
    await _runBusy(() async {
      await api.request('POST', '/api/settings/schedules', body: {
        'name': name,
        'command': command,
        'cron_expression': cronExpr,
        'enabled': false,
      });
      await fetchSchedules();
      noticeMessage = 'Scheduled workflow saved (Phase 4 runner).';
    });
  }

  Future<void> deleteSchedule(String id) async {
    await _runBusy(() async {
      await api.request('DELETE', '/api/settings/schedules/$id');
      await fetchSchedules();
    });
  }

  Future<T> _runBusy<T>(Future<T> Function() action, {T? fallback}) async {
    busy = true;
    errorMessage = null;
    noticeMessage = null;
    notifyListeners();
    try {
      return await action();
    } on ApiException catch (e) {
      errorMessage = e.message;
      if (fallback != null) return fallback;
      return Future.value(null as T);
    } catch (e) {
      errorMessage = e.toString();
      if (fallback != null) return fallback;
      return Future.value(null as T);
    } finally {
      busy = false;
      notifyListeners();
    }
  }
}
