class KannaConfig {
  /// Override at build time with:
  /// flutter run --dart-define=KANNA_API_URL=http://10.0.2.2:8000 (Android emulator)
  static const String apiBaseUrl = String.fromEnvironment(
    'KANNA_API_URL',
    defaultValue: 'http://127.0.0.1:8000',
  );
}
