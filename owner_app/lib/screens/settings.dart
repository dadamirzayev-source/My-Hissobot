import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:ota_update/ota_update.dart';

import '../api.dart';
import '../theme.dart';
import '../update.dart';

class SettingsScreen extends StatefulWidget {
  final VoidCallback onLogout;
  const SettingsScreen({super.key, required this.onLogout});
  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  AppVersion? _current;
  UpdateInfo? _update;
  bool _checking = false;
  bool _checked = false;
  String? _status;
  double? _progress;
  StreamSubscription<OtaEvent>? _sub;

  @override
  void initState() {
    super.initState();
    Updater.current().then((v) => mounted ? setState(() => _current = v) : null);
    _check();
  }

  @override
  void dispose() {
    _sub?.cancel();
    super.dispose();
  }

  Future<void> _check() async {
    setState(() {
      _checking = true;
      _status = null;
    });
    try {
      final u = await Updater.check();
      if (!mounted) return;
      setState(() {
        _update = u;
        _checked = true;
      });
    } catch (e) {
      if (mounted) setState(() => _status = 'Не удалось проверить: нет связи с сайтом обновлений.');
    } finally {
      if (mounted) setState(() => _checking = false);
    }
  }

  void _install() {
    final u = _update;
    if (u == null) return;
    setState(() {
      _progress = 0;
      _status = 'Скачивание…';
    });
    _sub?.cancel();
    _sub = Updater.install(u).listen((e) {
      if (!mounted) return;
      setState(() {
        switch (e.status) {
          case OtaStatus.DOWNLOADING:
            final p = double.tryParse(e.value ?? '') ?? 0;
            _progress = p / 100;
            _status = 'Скачивание… ${p.toStringAsFixed(0)}%';
          case OtaStatus.INSTALLING:
          case OtaStatus.INSTALLATION_DONE:
            _progress = null;
            _status = 'Откроется окно установки. Нажмите «Обновить» / «Установить».';
          case OtaStatus.PERMISSION_NOT_GRANTED_ERROR:
            _progress = null;
            _status = 'Разрешите установку из этого приложения (Android спросит) и нажмите «Обновить» ещё раз.';
          case OtaStatus.ALREADY_RUNNING_ERROR:
            _status = 'Обновление уже скачивается.';
          default:
            _progress = null;
            _status = 'Не получилось скачать обновление. Проверьте интернет и попробуйте ещё раз.';
        }
      });
    });
  }

  @override
  Widget build(BuildContext context) {
    final busy = _progress != null;
    return GlowScaffold(
      appBar: AppBar(title: const Text('Настройки')),
      body: ListView(padding: const EdgeInsets.only(top: 8, bottom: 24), children: [
        GlassCard(
          padding: const EdgeInsets.all(18),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Row(children: [
              IconTile(Icons.system_update_rounded),
              SizedBox(width: 14),
              Text('Обновление приложения', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
            ]),
            const SizedBox(height: 14),
            Text('Установлена версия: ${_current?.label ?? '…'}', style: const TextStyle(color: AppColors.muted)),
            const SizedBox(height: 10),
            if (_checking)
              const Text('Проверяю…')
            else if (_update != null) ...[
              Text('Есть новая версия: ${_update!.latest.label}',
                  style: const TextStyle(color: AppColors.green, fontWeight: FontWeight.w600)),
              if (_update!.notes.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text('Что нового: ${_update!.notes}'),
              ],
            ] else if (_checked)
              const Text('У вас последняя версия ✓', style: TextStyle(color: AppColors.green)),
            if (_status != null) ...[
              const SizedBox(height: 10),
              Text(_status!),
            ],
            if (busy) ...[
              const SizedBox(height: 10),
              LinearProgressIndicator(value: _progress == 0 ? null : _progress),
            ],
            const SizedBox(height: 16),
            if (_update != null)
              SizedBox(
                width: double.infinity,
                child: FilledButton.icon(
                  onPressed: busy ? null : _install,
                  icon: const Icon(Icons.download_rounded),
                  label: const Text('Обновить'),
                ),
              )
            else
              SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  onPressed: _checking ? null : _check,
                  icon: const Icon(Icons.refresh_rounded),
                  label: const Text('Проверить обновления'),
                ),
              ),
          ]),
        ),
        GlassCard(
          child: Column(children: [
            ListTile(
              leading: const IconTile(Icons.dns_outlined, size: 40),
              title: const Text('Сервер'),
              subtitle: Text(Api.i.server),
            ),
            ListTile(
              leading: const IconTile(Icons.logout_rounded, color: AppColors.red, size: 40),
              title: const Text('Выйти из аккаунта'),
              onTap: widget.onLogout,
            ),
          ]),
        ),
      ]),
    );
  }
}
