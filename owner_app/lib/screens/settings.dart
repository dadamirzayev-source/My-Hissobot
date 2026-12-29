import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:ota_update/ota_update.dart';

import '../api.dart';
import '../theme.dart';
import '../update.dart';
import '../widgets.dart';
import '../l10n.dart';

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
      if (mounted) setState(() => _status = tr('Не удалось проверить: нет связи с сайтом обновлений.', 'Tekshirib bo‘lmadi: yangilanish sayti bilan aloqa yo‘q.'));
    } finally {
      if (mounted) setState(() => _checking = false);
    }
  }

  void _install() {
    final u = _update;
    if (u == null) return;
    setState(() {
      _progress = 0;
      _status = tr('Скачивание…', 'Yuklab olinmoqda…');
    });
    _sub?.cancel();
    _sub = Updater.install(u).listen((e) {
      if (!mounted) return;
      setState(() {
        switch (e.status) {
          case OtaStatus.DOWNLOADING:
            final p = double.tryParse(e.value ?? '') ?? 0;
            _progress = p / 100;
            _status = tr('Скачивание… ${p.toStringAsFixed(0)}%', 'Yuklab olinmoqda… ${p.toStringAsFixed(0)}%');
          case OtaStatus.INSTALLING:
          case OtaStatus.INSTALLATION_DONE:
            _progress = null;
            _status = tr('Откроется окно установки. Нажмите «Обновить» / «Установить».', 'O‘rnatish oynasi ochiladi. «Обновить» / «Установить» (Yangilash / O‘rnatish) ni bosing.');
          case OtaStatus.PERMISSION_NOT_GRANTED_ERROR:
            _progress = null;
            _status = tr('Разрешите установку из этого приложения (Android спросит) и нажмите «Обновить» ещё раз.', 'Bu ilovadan o‘rnatishga ruxsat bering (Android so‘raydi) va «Yangilash»ni yana bosing.');
          case OtaStatus.ALREADY_RUNNING_ERROR:
            _status = tr('Обновление уже скачивается.', 'Yangilanish allaqachon yuklanmoqda.');
          default:
            _progress = null;
            _status = tr('Не получилось скачать обновление. Проверьте интернет и попробуйте ещё раз.', 'Yangilanishni yuklab bo‘lmadi. Internetni tekshiring va yana urinib ko‘ring.');
        }
      });
    });
  }

  @override
  Widget build(BuildContext context) {
    final busy = _progress != null;
    return GlowScaffold(
      appBar: AppBar(title: Text(tr('Настройки', 'Sozlamalar'))),
      body: ListView(padding: const EdgeInsets.only(top: 8, bottom: 24), children: [
        GlassCard(
          padding: const EdgeInsets.all(18),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Row(children: [
              IconTile(Icons.translate_rounded),
              SizedBox(width: 14),
              Text('Язык / Til', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
            ]),
            const SizedBox(height: 14),
            SizedBox(
              width: double.infinity,
              child: SegmentedButton<String>(
                showSelectedIcon: false,
                segments: const [
                  ButtonSegment(value: 'ru', label: Text('Русский')),
                  ButtonSegment(value: 'uz', label: Text('O‘zbekcha')),
                ],
                selected: {appLang.value},
                onSelectionChanged: (v) async {
                  await setLang(v.first);
                  if (mounted) setState(() {});
                },
              ),
            ),
          ]),
        ),
        GlassCard(
          padding: const EdgeInsets.all(18),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              IconTile(Icons.system_update_rounded),
              SizedBox(width: 14),
              Text(tr('Обновление приложения', 'Ilovani yangilash'), style: TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
            ]),
            const SizedBox(height: 14),
            Text(tr('Установлена версия: ${_current?.label ?? '…'}', 'O‘rnatilgan versiya: ${_current?.label ?? '…'}'), style: const TextStyle(color: AppColors.muted)),
            const SizedBox(height: 10),
            if (_checking)
              Text(tr('Проверяю…', 'Tekshirilmoqda…'))
            else if (_update != null) ...[
              Text(tr('Есть новая версия: ${_update!.latest.label}', 'Yangi versiya bor: ${_update!.latest.label}'),
                  style: const TextStyle(color: AppColors.green, fontWeight: FontWeight.w600)),
              if (_update!.notes.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(tr('Что нового: ${_update!.notes}', 'Yangiliklar: ${_update!.notes}')),
              ],
            ] else if (_checked)
              Text(tr('У вас последняя версия ✓', 'Sizda oxirgi versiya ✓'), style: TextStyle(color: AppColors.green)),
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
                  label: Text(tr('Обновить', 'Yangilash')),
                ),
              )
            else
              SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  onPressed: _checking ? null : _check,
                  icon: const Icon(Icons.refresh_rounded),
                  label: Text(tr('Проверить обновления', 'Yangilanishlarni tekshirish')),
                ),
              ),
          ]),
        ),
        GlassCard(
          padding: const EdgeInsets.all(18),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              const IconTile(Icons.backup_outlined),
              const SizedBox(width: 14),
              Expanded(child: Text(tr('Копия данных', 'Ma’lumotlar nusxasi'), style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600))),
            ]),
            const SizedBox(height: 10),
            Text(
              tr('Каждый день в 23:00 бот присылает вам в Telegram Excel со всеми данными и файл для восстановления. По воскресеньям — ещё фото товаров и чеков.',
                  'Har kuni 23:00 da bot Telegramga barcha ma’lumotlar bilan Excel va tiklash faylini yuboradi. Yakshanba kunlari — tovar va chek rasmlari ham.'),
              style: const TextStyle(color: AppColors.muted),
            ),
            const SizedBox(height: 12),
            SizedBox(
              width: double.infinity,
              child: OutlinedButton.icon(
                onPressed: () async {
                  if (await guard(context, () => Api.i.post('/api/backup/send')) != null && context.mounted) {
                    showOk(context, tr('Готово. Копия придёт в Telegram через минуту', 'Tayyor. Nusxa bir daqiqada Telegramga keladi'));
                  }
                },
                icon: const Icon(Icons.send_rounded),
                label: Text(tr('Копия сейчас', 'Hozir nusxa olish')),
              ),
            ),
          ]),
        ),
        GlassCard(
          child: Column(children: [
            ListTile(
              leading: const IconTile(Icons.dns_outlined, size: 40),
              title: Text(tr('Сервер', 'Server')),
              subtitle: Text(Api.i.server),
            ),
            ListTile(
              leading: const IconTile(Icons.logout_rounded, color: AppColors.red, size: 40),
              title: Text(tr('Выйти из аккаунта', 'Akkauntdan chiqish')),
              onTap: widget.onLogout,
            ),
          ]),
        ),
      ]),
    );
  }
}
