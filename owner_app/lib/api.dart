import 'dart:async';
import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';
import 'l10n.dart';

class ApiError implements Exception {
  final String message;
  final int status;
  ApiError(this.message, [this.status = 0]);
  @override
  String toString() => message;
}

/// Клиент API. Адрес сервера и токен хранятся в защищённом хранилище телефона.
class Api {
  Api._();
  static final Api i = Api._();

  static const defaultServer = 'http://188.227.106.113:8010';
  final _store = const FlutterSecureStorage();
  // Одно постоянное соединение (keep-alive): не открываем новое на каждый запрос — так заметно быстрее.
  http.Client _http = http.Client();

  /// Только для тестов: подменить HTTP-клиент.
  set httpForTests(http.Client c) => _http = c;
  static const _timeout = Duration(seconds: 15);
  String server = defaultServer;
  String? token;

  /// Вызывается, когда сервер сказал «нужно войти заново».
  void Function()? onUnauthorized;

  Future<void> load() async {
    server = await readSecret('server') ?? defaultServer;
    token = await readSecret('token');
  }

  Future<void> saveSession(String srv, String tok) async {
    server = srv;
    token = tok;
    await _store.write(key: 'server', value: srv);
    await _store.write(key: 'token', value: tok);
  }

  /// Сбросить вход. PIN (а с ним и вход по отпечатку) сохраняется, чтобы после
  /// повторного входа не настраивать всё заново; forgetPin — только после 5 неверных PIN.
  Future<void> clearSession({bool forgetPin = false}) async {
    token = null;
    await _store.delete(key: 'token');
    if (forgetPin) await _store.delete(key: 'pin');
  }

  Future<String?> readSecret(String k) async {
    try {
      return await _store.read(key: k);
    } catch (_) {
      return null; // хранилище не прочиталось — попросим войти / задать PIN заново
    }
  }
  Future<void> writeSecret(String k, String v) => _store.write(key: k, value: v);

  String url(String path) => path.startsWith('http') ? path : '$server$path';

  /// Заголовок входа — для картинок, которые грузятся напрямую (фото чека).
  Map<String, String> get authHeaders => {if (token != null) 'Authorization': 'Bearer $token'};

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
      };

  Future<dynamic> _handle(http.Response r) async {
    dynamic body;
    try {
      body = r.body.isEmpty ? null : jsonDecode(utf8.decode(r.bodyBytes));
    } catch (_) {
      body = null;
    }
    if (r.statusCode >= 200 && r.statusCode < 300) return body;
    final msg = (body is Map && body['detail'] is String) ? body['detail'] as String : tr('Ошибка сервера (${r.statusCode})', 'Server xatosi (${r.statusCode})');
    if (r.statusCode == 401 && token != null) {
      await clearSession();
      onUnauthorized?.call();
    }
    throw ApiError(msg, r.statusCode);
  }

  Future<dynamic> _wrap(Future<http.Response> Function() f) async {
    try {
      return await _handle(await f().timeout(_timeout));
    } on ApiError {
      rethrow;
    } on TimeoutException {
      throw ApiError(tr('Сервер не ответил за 15 секунд. Проверьте интернет и нажмите «Повторить»', 'Server 15 soniyada javob bermadi. Internetni tekshiring va «Qayta urinish»ni bosing'));
    } catch (_) {
      throw ApiError(tr('Нет связи с сервером. Проверьте интернет и адрес сервера', 'Server bilan aloqa yo‘q. Internet va server manzilini tekshiring'));
    }
  }

  Future<dynamic> get(String path) => _wrap(() => _http.get(Uri.parse(url(path)), headers: _headers));

  Future<dynamic> post(String path, [Object? body]) =>
      _wrap(() => _http.post(Uri.parse(url(path)), headers: _headers, body: jsonEncode(body ?? {})));

  Future<dynamic> patch(String path, Object body) =>
      _wrap(() => _http.patch(Uri.parse(url(path)), headers: _headers, body: jsonEncode(body)));

  Future<dynamic> delete(String path) => _wrap(() => _http.delete(Uri.parse(url(path)), headers: _headers));

  Future<dynamic> upload(String path, String filePath, String contentType) => _wrap(() async {
        final req = http.MultipartRequest('POST', Uri.parse(url(path)));
        if (token != null) req.headers['Authorization'] = 'Bearer $token';
        req.files.add(await http.MultipartFile.fromPath('file', filePath, contentType: MediaType.parse(contentType)));
        return http.Response.fromStream(await _http.send(req));
      });
}
