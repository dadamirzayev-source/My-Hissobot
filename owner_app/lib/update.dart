import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:ota_update/ota_update.dart';
import 'package:package_info_plus/package_info_plus.dart';
import 'l10n.dart';

/// Где лежит последняя сборка (страница загрузки на GitHub Pages).
const updateBase = 'https://dadamirzayev-source.github.io/My-Hissobot/apk';

class AppVersion {
  final String version;
  final int build;
  const AppVersion(this.version, this.build);
  String get label => tr('$version (сборка $build)', '$version (yig‘ma $build)');
}

class UpdateInfo {
  final AppVersion latest;
  final String notes;
  final String url;
  final String? sha256;
  const UpdateInfo(this.latest, this.notes, this.url, this.sha256);
}

class Updater {
  static Future<AppVersion> current() async {
    final p = await PackageInfo.fromPlatform();
    return AppVersion(p.version, int.tryParse(p.buildNumber) ?? 0);
  }

  /// Возвращает сведения о новой версии или null, если уже стоит последняя.
  static Future<UpdateInfo?> check() async {
    final now = await current();
    final r = await http
        .get(Uri.parse('$updateBase/version.json?t=${DateTime.now().millisecondsSinceEpoch}'))
        .timeout(const Duration(seconds: 15));
    if (r.statusCode != 200) throw Exception(tr('Не удалось проверить обновления (код ${r.statusCode})', 'Yangilanishlarni tekshirib bo‘lmadi (kod ${r.statusCode})'));
    final j = jsonDecode(utf8.decode(r.bodyBytes)) as Map<String, dynamic>;
    final latest = AppVersion('${j['version'] ?? ''}', (j['build'] as num?)?.toInt() ?? 0);
    if (latest.build <= now.build) return null;
    final file = '${j['file'] ?? 'MY-HISSOBOT.apk'}';
    return UpdateInfo(latest, '${j['notes'] ?? ''}', '$updateBase/$file?b=${latest.build}', j['sha256'] as String?);
  }

  /// Скачивает APK и открывает установщик Android. Поток событий — прогресс.
  static Stream<OtaEvent> install(UpdateInfo info) =>
      OtaUpdate().execute(info.url, destinationFilename: 'MY-HISSOBOT.apk', sha256checksum: info.sha256);
}
