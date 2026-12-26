class UserProfile {
  final String id;
  final String email;
  final String fullName;
  final String themePreference;
  final bool demoModeEnabled;

  const UserProfile({
    required this.id,
    required this.email,
    required this.fullName,
    required this.themePreference,
    required this.demoModeEnabled,
  });

  factory UserProfile.fromJson(Map<String, dynamic> json) => UserProfile(
        id: json['id']?.toString() ?? '',
        email: json['email']?.toString() ?? '',
        fullName: json['full_name']?.toString() ?? '',
        themePreference: json['theme_preference']?.toString() ?? 'system',
        demoModeEnabled: json['demo_mode_enabled'] == true,
      );
}

class OAuthConnection {
  final String id;
  final String provider;
  final List<String> services;
  final String? accountEmail;
  final String? accountLabel;
  final List<String> grantedScopes;
  final String status;
  final bool isDemo;
  final String? lastError;

  const OAuthConnection({
    required this.id,
    required this.provider,
    required this.services,
    required this.accountEmail,
    required this.accountLabel,
    required this.grantedScopes,
    required this.status,
    required this.isDemo,
    required this.lastError,
  });

  factory OAuthConnection.fromJson(Map<String, dynamic> json) => OAuthConnection(
        id: json['id']?.toString() ?? '',
        provider: json['provider']?.toString() ?? '',
        services: List<String>.from(json['services'] ?? const []),
        accountEmail: json['account_email']?.toString(),
        accountLabel: json['account_label']?.toString(),
        grantedScopes: List<String>.from(json['granted_scopes'] ?? const []),
        status: json['status']?.toString() ?? 'disconnected',
        isDemo: json['is_demo'] == true,
        lastError: json['last_error']?.toString(),
      );
}

class MCPToolModel {
  final String id;
  final String serverId;
  final String name;
  final String description;
  final Map<String, dynamic> inputSchema;
  final String permissionCategory;
  final bool enabled;
  final bool requiresApproval;

  const MCPToolModel({
    required this.id,
    required this.serverId,
    required this.name,
    required this.description,
    required this.inputSchema,
    required this.permissionCategory,
    required this.enabled,
    required this.requiresApproval,
  });

  factory MCPToolModel.fromJson(Map<String, dynamic> json) => MCPToolModel(
        id: json['id']?.toString() ?? '',
        serverId: json['server_id']?.toString() ?? '',
        name: json['name']?.toString() ?? '',
        description: json['description']?.toString() ?? '',
        inputSchema: Map<String, dynamic>.from(json['input_schema'] ?? const {}),
        permissionCategory: json['permission_category']?.toString() ?? 'READ',
        enabled: json['enabled'] == true,
        requiresApproval: json['requires_approval'] == true,
      );
}

class MCPServerModel {
  final String id;
  final String name;
  final String description;
  final String transport;
  final String? endpointUrl;
  final String? command;
  final List<String> args;
  final bool trustedByUser;
  final bool stdioExecutionConsent;
  final String defaultPermission;
  final String status;
  final String? protocolVersion;
  final Map<String, dynamic> capabilities;
  final String? lastError;
  final List<MCPToolModel> tools;

  const MCPServerModel({
    required this.id,
    required this.name,
    required this.description,
    required this.transport,
    required this.endpointUrl,
    required this.command,
    required this.args,
    required this.trustedByUser,
    required this.stdioExecutionConsent,
    required this.defaultPermission,
    required this.status,
    required this.protocolVersion,
    required this.capabilities,
    required this.lastError,
    required this.tools,
  });

  factory MCPServerModel.fromJson(Map<String, dynamic> json) => MCPServerModel(
        id: json['id']?.toString() ?? '',
        name: json['name']?.toString() ?? '',
        description: json['description']?.toString() ?? '',
        transport: json['transport']?.toString() ?? 'streamable_http',
        endpointUrl: json['endpoint_url']?.toString(),
        command: json['command']?.toString(),
        args: List<String>.from(json['args'] ?? const []),
        trustedByUser: json['trusted_by_user'] == true,
        stdioExecutionConsent: json['stdio_execution_consent'] == true,
        defaultPermission: json['default_permission']?.toString() ?? 'READ',
        status: json['status']?.toString() ?? 'disconnected',
        protocolVersion: json['protocol_version']?.toString(),
        capabilities: Map<String, dynamic>.from(json['capabilities'] ?? const {}),
        lastError: json['last_error']?.toString(),
        tools: (json['tools'] as List<dynamic>? ?? const [])
            .map((e) => MCPToolModel.fromJson(Map<String, dynamic>.from(e as Map)))
            .toList(),
      );
}

class PermissionGrantModel {
  final String id;
  final String service;
  final String category;
  final bool granted;
  final bool requireApproval;

  const PermissionGrantModel({
    required this.id,
    required this.service,
    required this.category,
    required this.granted,
    required this.requireApproval,
  });

  factory PermissionGrantModel.fromJson(Map<String, dynamic> json) =>
      PermissionGrantModel(
        id: json['id']?.toString() ?? '',
        service: json['service']?.toString() ?? '',
        category: json['category']?.toString() ?? 'READ',
        granted: json['granted'] == true,
        requireApproval: json['require_approval'] == true,
      );
}

class ApprovalRequestModel {
  final String id;
  final String? runId;
  final String? stepId;
  final String service;
  final String toolName;
  final String actionName;
  final String affectedResource;
  final String permissionCategory;
  final Map<String, dynamic> parameters;
  final String actionHash;
  final String status;
  final String? decisionNote;

  const ApprovalRequestModel({
    required this.id,
    required this.runId,
    required this.stepId,
    required this.service,
    required this.toolName,
    required this.actionName,
    required this.affectedResource,
    required this.permissionCategory,
    required this.parameters,
    required this.actionHash,
    required this.status,
    required this.decisionNote,
  });

  factory ApprovalRequestModel.fromJson(Map<String, dynamic> json) =>
      ApprovalRequestModel(
        id: json['id']?.toString() ?? '',
        runId: json['run_id']?.toString(),
        stepId: json['step_id']?.toString(),
        service: json['service']?.toString() ?? '',
        toolName: json['tool_name']?.toString() ?? '',
        actionName: json['action_name']?.toString() ?? '',
        affectedResource: json['affected_resource']?.toString() ?? '',
        permissionCategory: json['permission_category']?.toString() ?? 'WRITE',
        parameters: Map<String, dynamic>.from(json['parameters'] ?? const {}),
        actionHash: json['action_hash']?.toString() ?? '',
        status: json['status']?.toString() ?? 'pending',
        decisionNote: json['decision_note']?.toString(),
      );
}

class AutomationStepModel {
  final String id;
  final int stepOrder;
  final String title;
  final String service;
  final String toolName;
  final String permissionCategory;
  final String status;
  final int attempts;
  final String? errorMessage;

  const AutomationStepModel({
    required this.id,
    required this.stepOrder,
    required this.title,
    required this.service,
    required this.toolName,
    required this.permissionCategory,
    required this.status,
    required this.attempts,
    required this.errorMessage,
  });

  factory AutomationStepModel.fromJson(Map<String, dynamic> json) =>
      AutomationStepModel(
        id: json['id']?.toString() ?? '',
        stepOrder: (json['step_order'] as num?)?.toInt() ?? 0,
        title: json['title']?.toString() ?? '',
        service: json['service']?.toString() ?? '',
        toolName: json['tool_name']?.toString() ?? '',
        permissionCategory: json['permission_category']?.toString() ?? 'READ',
        status: json['status']?.toString() ?? 'pending',
        attempts: (json['attempts'] as num?)?.toInt() ?? 0,
        errorMessage: json['error_message']?.toString(),
      );
}

class AutomationRunModel {
  final String id;
  final String command;
  final String intent;
  final List<String> servicesInvolved;
  final String plannerMode;
  final bool isDemo;
  final String status;
  final String? summary;
  final List<String> securityWarnings;
  final double? durationMs;
  final String createdAt;
  final List<AutomationStepModel> steps;

  const AutomationRunModel({
    required this.id,
    required this.command,
    required this.intent,
    required this.servicesInvolved,
    required this.plannerMode,
    required this.isDemo,
    required this.status,
    required this.summary,
    required this.securityWarnings,
    required this.durationMs,
    required this.createdAt,
    required this.steps,
  });

  factory AutomationRunModel.fromJson(Map<String, dynamic> json) =>
      AutomationRunModel(
        id: json['id']?.toString() ?? '',
        command: json['command']?.toString() ?? '',
        intent: json['intent']?.toString() ?? '',
        servicesInvolved: List<String>.from(json['services_involved'] ?? const []),
        plannerMode: json['planner_mode']?.toString() ?? 'deterministic',
        isDemo: json['is_demo'] == true,
        status: json['status']?.toString() ?? 'planned',
        summary: json['summary']?.toString(),
        securityWarnings: List<String>.from(json['security_warnings'] ?? const []),
        durationMs: (json['duration_ms'] as num?)?.toDouble(),
        createdAt: json['created_at']?.toString() ?? '',
        steps: (json['steps'] as List<dynamic>? ?? const [])
            .map((e) => AutomationStepModel.fromJson(Map<String, dynamic>.from(e as Map)))
            .toList(),
      );
}

class AuditLogModel {
  final String id;
  final String eventType;
  final String? service;
  final String? toolName;
  final String? permissionCategory;
  final String? decision;
  final String? actionHash;
  final String createdAt;

  const AuditLogModel({
    required this.id,
    required this.eventType,
    required this.service,
    required this.toolName,
    required this.permissionCategory,
    required this.decision,
    required this.actionHash,
    required this.createdAt,
  });

  factory AuditLogModel.fromJson(Map<String, dynamic> json) => AuditLogModel(
        id: json['id']?.toString() ?? '',
        eventType: json['event_type']?.toString() ?? '',
        service: json['service']?.toString(),
        toolName: json['tool_name']?.toString(),
        permissionCategory: json['permission_category']?.toString(),
        decision: json['decision']?.toString(),
        actionHash: json['action_hash']?.toString(),
        createdAt: json['created_at']?.toString() ?? '',
      );
}
