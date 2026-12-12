import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import '../widgets.dart';
import 'home.dart';
import 'lock.dart';
import '../l10n.dart';

/// Вход: адрес сервера + пароль, затем подтверждение в Telegram-боте.
class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _server = TextEditingController(text: Api.i.server);
  final _password = TextEditingController();
  bool _busy = false;
  String? _waiting;
  Timer? _timer;

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _login() async {
    var srv = _server.text.trim();
    if (srv.endsWith('/')) srv = srv.substring(0, srv.length - 1);
    if (!srv.startsWith('http')) srv = 'http://$srv';
    Api.i.server = srv;
    setState(() => _busy = true);
    final r = await guard(context, () => Api.i.post('/api/auth/login', {'password': _password.text, 'device': 'Android'}));
    if (r == null) {
      setState(() => _busy = false);
      return;
    }
    final id = r['request_id'] as String;
    setState(() => _waiting = tr('Откройте Telegram-бот и нажмите «✅ Разрешить»', 'Telegram-botni oching va «✅ Ruxsat berish»ni bosing'));
    final started = DateTime.now();
    _timer = Timer.periodic(const Duration(seconds: 2), (t) async {
      try {
        final st = await Api.i.get('/api/auth/login/$id');
        final status = st['status'];
        if (status == 'approved' && st['token'] != null) {
          t.cancel();
          await Api.i.saveSession(srv, st['token']);
          // PIN уже есть — сразу в приложение (в следующий раз: отпечаток или PIN); нет — придумать PIN
          final hasPin = await Api.i.readSecret('pin') != null;
          if (!mounted) return;
          Navigator.of(context).pushAndRemoveUntil(
              MaterialPageRoute(builder: (_) => hasPin ? const HomeScreen() : const LockScreen(next: HomeScreen(), setup: true)),
              (_) => false);
        } else if (status != 'pending' || DateTime.now().difference(started).inMinutes >= 3) {
          t.cancel();
          if (!mounted) return;
          setState(() {
            _busy = false;
            _waiting = null;
          });
          showError(context, ApiError(status == 'denied' ? tr('Вход запрещён в боте', 'Botda kirish taqiqlandi') : tr('Время ожидания истекло. Попробуйте ещё раз', 'Kutish vaqti tugadi. Yana urinib ko‘ring')));
        }
      } catch (_) {/* сеть моргнула — пробуем дальше */}
    });
  }

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      body: SafeArea(
        child: ListView(padding: const EdgeInsets.all(24), children: [
          const SizedBox(height: 40),
          Text('Nano Energy', textAlign: TextAlign.center, style: Theme.of(context).textTheme.headlineMedium),
          const SizedBox(height: 8),
          Text(tr('Вход владельца', 'Kirish'), textAlign: TextAlign.center),
          const SizedBox(height: 32),
          TextField(
            controller: _server,
            enabled: !_busy,
            keyboardType: TextInputType.url,
            decoration: InputDecoration(labelText: tr('Адрес сервера', 'Server manzili'), border: OutlineInputBorder()),
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _password,
            enabled: !_busy,
            obscureText: true,
            decoration: InputDecoration(labelText: tr('Пароль', 'Parol'), border: OutlineInputBorder()),
            onSubmitted: (_) => _login(),
          ),
          const SizedBox(height: 24),
          if (_waiting != null) ...[
            const Center(child: CircularProgressIndicator()),
            const SizedBox(height: 16),
            Text(_waiting!, textAlign: TextAlign.center, style: const TextStyle(fontSize: 16)),
          ] else ...[
            FilledButton(onPressed: _busy ? null : _login, child: Padding(
              padding: EdgeInsets.all(12), child: Text(tr('Войти', 'Kirish')))),
            const SizedBox(height: 16),
            Text(tr('Забыли пароль? В Telegram-боте нажмите «🔑 Сменить пароль» и задайте новый.', 'Parolni unutdingizmi? Telegram-botda «🔑 Сменить пароль»ni bosing va yangisini kiriting.'),
                textAlign: TextAlign.center, style: TextStyle(color: AppColors.muted, fontSize: 13)),
          ],
        ]),
      ),
    );
  }
}
