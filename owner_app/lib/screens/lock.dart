import 'dart:convert';

import 'package:crypto/crypto.dart';
import 'package:local_auth/local_auth.dart';
import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import 'login.dart';
import '../l10n.dart';

String _hash(String pin) => sha256.convert(utf8.encode('hissobot:$pin')).toString();

/// Разблокировка: отпечаток пальца или PIN. setup=true — придумать PIN после входа.
class LockScreen extends StatefulWidget {
  final Widget next;
  final bool setup;
  const LockScreen({super.key, required this.next, this.setup = false});
  @override
  State<LockScreen> createState() => _LockScreenState();
}

class _LockScreenState extends State<LockScreen> {
  final _auth = LocalAuthentication();
  String _pin = '';
  String? _first; // при установке: первый ввод
  String? _saved;
  bool _setup = false;
  int _errors = 0;
  String _hint = '';

  @override
  void initState() {
    super.initState();
    _init();
  }

  Future<void> _init() async {
    _saved = await Api.i.readSecret('pin');
    setState(() {
      _setup = widget.setup || _saved == null;
      _hint = _setup ? tr('Придумайте PIN-код из 4 цифр', '4 raqamli PIN-kod o‘ylab toping') : tr('Введите PIN-код', 'PIN-kodni kiriting');
    });
    if (!_setup) _biometric();
  }

  Future<void> _biometric() async {
    try {
      if (!await _auth.isDeviceSupported()) return;
      final ok = await _auth.authenticate(localizedReason: tr('Вход в Nano Energy', 'Nano Energy ga kirish'));
      if (ok) _open();
    } catch (_) {/* нет отпечатка — остаётся PIN */}
  }

  void _open() {
    if (!mounted) return;
    Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => widget.next));
  }

  Future<void> _digit(String d) async {
    if (_pin.length >= 4) return;
    setState(() => _pin += d);
    if (_pin.length < 4) return;
    if (_setup) {
      if (_first == null) {
        setState(() {
          _first = _pin;
          _pin = '';
          _hint = tr('Повторите PIN-код', 'PIN-kodni takrorlang');
        });
      } else if (_first == _pin) {
        await Api.i.writeSecret('pin', _hash(_pin));
        _open();
      } else {
        setState(() {
          _first = null;
          _pin = '';
          _hint = tr('PIN-коды не совпали. Придумайте PIN-код из 4 цифр', 'PIN-kodlar mos kelmadi. 4 raqamli PIN-kod o‘ylab toping');
        });
      }
      return;
    }
    if (_hash(_pin) == _saved) {
      _open();
      return;
    }
    _errors++;
    if (_errors >= 5) {
      await Api.i.clearSession(forgetPin: true);
      if (!mounted) return;
      Navigator.of(context).pushAndRemoveUntil(MaterialPageRoute(builder: (_) => const LoginScreen()), (_) => false);
      return;
    }
    setState(() {
      _pin = '';
      _hint = tr('Неверный PIN. Осталось попыток: ${5 - _errors}', 'PIN noto‘g‘ri. Qolgan urinishlar: ${5 - _errors}');
    });
  }

  Widget _key(String label, {VoidCallback? onTap, IconData? icon}) => SizedBox(
        width: 80,
        height: 80,
        child: TextButton(
          onPressed: onTap ?? () => _digit(label),
          child: icon != null ? Icon(icon, size: 30) : Text(label, style: const TextStyle(fontSize: 28)),
        ),
      );

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      body: SafeArea(
        child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
          const Icon(Icons.lock_outline, size: 48),
          const SizedBox(height: 16),
          Text(_hint, textAlign: TextAlign.center, style: const TextStyle(fontSize: 18)),
          const SizedBox(height: 24),
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: List.generate(
              4,
              (i) => Container(
                margin: const EdgeInsets.all(8),
                width: 16,
                height: 16,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: i < _pin.length ? Theme.of(context).colorScheme.primary : const Color(0x33FFFFFF),
                ),
              ),
            ),
          ),
          const SizedBox(height: 24),
          for (final row in [
            ['1', '2', '3'],
            ['4', '5', '6'],
            ['7', '8', '9'],
          ])
            Row(mainAxisAlignment: MainAxisAlignment.center, children: row.map((d) => _key(d)).toList()),
          Row(mainAxisAlignment: MainAxisAlignment.center, children: [
            _setup ? const SizedBox(width: 80) : _key('', icon: Icons.fingerprint, onTap: _biometric),
            _key('0'),
            _key('', icon: Icons.backspace_outlined, onTap: () {
              if (_pin.isNotEmpty) setState(() => _pin = _pin.substring(0, _pin.length - 1));
            }),
          ]),
        ]),
      ),
    );
  }
}
