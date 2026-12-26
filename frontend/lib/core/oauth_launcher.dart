import 'package:url_launcher/url_launcher.dart';

class OAuthLauncher {
  /// Launches the official provider OAuth authorization URL in a platform-appropriate external browser.
  static Future<bool> launchAuthorizationUrl(String url) async {
    final uri = Uri.tryParse(url);
    if (uri == null) return false;
    return launchUrl(uri, mode: LaunchMode.externalApplication);
  }
}
