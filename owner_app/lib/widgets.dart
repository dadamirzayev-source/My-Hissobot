import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'dec.dart';
import 'format.dart';
import 'theme.dart';
import 'l10n.dart';

void showError(BuildContext context, Object e) {
  if (!context.mounted) return;
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(
    content: Text(e is ApiError ? e.message : tr('Ошибка: $e', 'Xato: $e')),
    backgroundColor: const Color(0xFF7A1F2E),
  ));
}

void showOk(BuildContext context, String text) {
  if (!context.mounted) return;
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
}

/// Выполняет действие с сообщением об ошибке. Возвращает результат или null.
Future<T?> guard<T>(BuildContext context, Future<T> Function() f) async {
  try {
    return await f();
  } catch (e) {
    if (context.mounted) showError(context, e);
    return null;
  }
}

/// Загрузка данных с индикатором, ошибкой, «Повторить» и обновлением жестом вниз.
class Loader extends StatelessWidget {
  final Future<dynamic> future;
  final Future<void> Function() onRefresh;
  final Widget Function(dynamic data) builder;
  const Loader({super.key, required this.future, required this.onRefresh, required this.builder});

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<dynamic>(
      future: future,
      builder: (context, snap) {
        if (snap.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snap.hasError) {
          final msg = snap.error is ApiError ? (snap.error as ApiError).message : '${snap.error}';
          return Center(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                Text(msg, textAlign: TextAlign.center),
                const SizedBox(height: 12),
                FilledButton(onPressed: onRefresh, child: Text(tr('Повторить', 'Qayta urinish'))),
              ]),
            ),
          );
        }
        return RefreshIndicator(onRefresh: onRefresh, child: builder(snap.data));
      },
    );
  }
}

class Empty extends StatelessWidget {
  final String text;
  final IconData icon;
  const Empty(this.text, {super.key, this.icon = Icons.description_outlined});
  @override
  Widget build(BuildContext context) => ListView(children: [EmptyState(text, icon: icon)]);
}

class Section extends StatelessWidget {
  final String title;
  final List<Widget> children;
  final Widget? trailing;
  final IconData? icon;
  final Color iconColor;
  const Section(this.title, this.children,
      {super.key, this.trailing, this.icon, this.iconColor = AppColors.accentLight});
  @override
  Widget build(BuildContext context) => GlassCard(
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 8, 4),
            child: Row(children: [
              if (icon != null) ...[IconTile(icon!, color: iconColor, size: 38), const SizedBox(width: 12)],
              Expanded(
                child: Text(title, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800, color: AppColors.text)),
              ),
              ?trailing,
            ]),
          ),
          ...children,
        ]),
      );
}

class CommentResult {
  final String comment;
  CommentResult(this.comment);
}

/// Диалог «Подтвердить/Отклонить с комментарием». null — нажали «Отмена».
Future<CommentResult?> askComment(BuildContext context, String title, String okText,
    {String? hint, bool required = false}) {
  hint ??= tr('Комментарий (необязательно)', 'Izoh (ixtiyoriy)');
  final c = TextEditingController();
  return showDialog<CommentResult>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title),
      content: TextField(
        controller: c,
        autofocus: true,
        maxLength: 1000,
        maxLines: 3,
        minLines: 1,
        decoration: InputDecoration(hintText: hint),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: Text(tr('Отмена', 'Bekor'))),
        FilledButton(
          onPressed: () {
            if (required && c.text.trim().isEmpty) return;
            Navigator.pop(ctx, CommentResult(c.text.trim()));
          },
          child: Text(okText),
        ),
      ],
    ),
  );
}

/// Поле для денег/количества: принимает запятую и точку.
class NumberField extends StatelessWidget {
  final TextEditingController controller;
  final String label;
  final bool signed;
  final String? suffix;
  final ValueChanged<String>? onChanged;
  const NumberField(this.controller, this.label, {super.key, this.signed = false, this.suffix, this.onChanged});
  @override
  Widget build(BuildContext context) => TextFormField(
        controller: controller,
        onChanged: onChanged,
        keyboardType: TextInputType.numberWithOptions(decimal: true, signed: signed),
        decoration: InputDecoration(labelText: label, suffixText: suffix),
        validator: (v) => (v == null || v.trim().isEmpty)
            ? null
            : (Dec.tryParse(v) == null ? tr('Введите число', 'Son kiriting') : null),
      );
}

String? numOrNull(TextEditingController c) {
  final d = Dec.tryParse(c.text);
  return d?.toApi();
}


/// Сумма в долларах подозрительно большая — скорее всего, перепутали со сумами.
/// Возвращает true, если можно продолжать.
Future<bool> checkBigUsd(BuildContext context, Map<String, Dec> totals) async {
  final usd = totals['USD'];
  if (usd == null || !(usd > Dec.parse('50000'))) return true;
  final ok = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(tr('Точно доллары?', 'Rostdan dollarmi?')),
      content: Text(tr('Сумма ${money(usd.toApi(), 'USD')} — в долларах.\nЕсли это сумы, нажмите «Исправить» и выберите UZS.', 'Summa ${money(usd.toApi(), 'USD')} — dollarda.\nAgar bu so‘m bo‘lsa, «Tuzatish»ni bosing va UZS ni tanlang.')),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(tr('Исправить', 'Tuzatish'))),
        FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(tr('Да, доллары', 'Ha, dollar'))),
      ],
    ),
  );
  return ok == true;
}


/// Как показываем валюту на кнопках и в полях: доллар — «$», сум — «SUM».
const curLabel = {'USD': r'$', 'UZS': 'SUM'};

/// Переключатель валюты: [$] [SUM].
Widget currencyPicker(String cur, ValueChanged<String> onChanged) => SegmentedButton<String>(
      showSelectedIcon: false,
      segments: const [ButtonSegment(value: 'USD', label: Text(r'$')), ButtonSegment(value: 'UZS', label: Text('SUM'))],
      selected: {cur},
      onSelectionChanged: (s) => onChanged(s.first),
    );

/// Валюта по сумме, пока её не выбрали вручную: меньше 10 000 — доллары, от 10 000 — сумы.
String? guessCurrency(String text) {
  final d = Dec.tryParse(text);
  if (d == null || !d.isPositive) return null;
  return d < Dec.parse('10000') ? 'USD' : 'UZS';
}
