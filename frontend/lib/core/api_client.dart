import 'dart:convert';

import 'package:http/http.dart' as http;

import 'config.dart';

class ApiException implements Exception {
  final int statusCode;
  final String message;

  const ApiException(this.statusCode, this.message);

  @override
  String toString() => message;
}

class KannaApiClient {
  final String baseUrl;
  String? accessToken;
  String? refreshToken;
  Future<bool> Function()? onRefreshRequired;

  KannaApiClient({String? baseUrl}) : baseUrl = baseUrl ?? KannaConfig.apiBaseUrl;

  Map<String, String> _headers() => {
        'Content-Type': 'application/json',
        if (accessToken != null && accessToken!.isNotEmpty)
          'Authorization': 'Bearer $accessToken',
      };

  Future<dynamic> request(
    String method,
    String path, {
    Map<String, dynamic>? body,
    bool retryAuth = true,
  }) async {
    final uri = Uri.parse('$baseUrl$path');
    final encoded = body != null ? jsonEncode(body) : null;
    late http.Response resp;

    switch (method.toUpperCase()) {
      case 'GET':
        resp = await http.get(uri, headers: _headers());
        break;
      case 'POST':
        resp = await http.post(uri, headers: _headers(), body: encoded);
        break;
      case 'PUT':
        resp = await http.put(uri, headers: _headers(), body: encoded);
        break;
      case 'PATCH':
        resp = await http.patch(uri, headers: _headers(), body: encoded);
        break;
      case 'DELETE':
        resp = await http.delete(uri, headers: _headers());
        break;
      default:
        throw ApiException(500, 'Unsupported HTTP method: $method');
    }

    if (resp.statusCode == 401 && retryAuth && onRefreshRequired != null) {
      final refreshed = await onRefreshRequired!();
      if (refreshed) {
        return request(method, path, body: body, retryAuth: false);
      }
    }

    if (resp.statusCode == 204 || resp.body.isEmpty) {
      return null;
    }

    dynamic decoded;
    try {
      decoded = jsonDecode(resp.body);
    } catch (_) {
      decoded = {'detail': resp.body};
    }

    if (resp.statusCode >= 400) {
      final detail = decoded is Map ? decoded['detail'] : resp.body;
      final message = detail is Map
          ? (detail['message']?.toString() ?? detail.toString())
          : (detail?.toString() ?? 'Request failed (${resp.statusCode})');
      throw ApiException(resp.statusCode, message);
    }
    return decoded;
  }
}
