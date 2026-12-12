import 'package:material_ui/material_ui.dart';

import 'api.dart';

/// Язык приложения: 'ru' или 'uz' (узбекский латиницей).
final appLang = ValueNotifier<String>('ru');

/// Текст на выбранном языке.
String tr(String ru, String uz) => appLang.value == 'uz' ? uz : ru;

Future<void> loadLang() async {
  final v = await Api.i.readSecret('lang');
  if (v == 'ru' || v == 'uz') appLang.value = v!;
}

/// Сменить язык, запомнить и перерисовать все открытые экраны.
Future<void> setLang(String lang) async {
  if (appLang.value == lang) return;
  appLang.value = lang;
  await Api.i.writeSecret('lang', lang);
  void mark(Element e) {
    e.markNeedsBuild();
    e.visitChildren(mark);
  }
  WidgetsBinding.instance.rootElement?.visitChildren(mark);
}
