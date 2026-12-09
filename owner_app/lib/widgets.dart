import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'dec.dart';

void showError(BuildContext context, Object e) {
  if (!context.mounted) return;
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(
    content: Text(e is ApiError ? e.message : 'Ошибка: $e'),
    backgroundColor: Colors.red.shade700,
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
                FilledButton(onPressed: onRefresh, child: const Text('Повторить')),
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
  const Empty(this.text, {super.key});
  @override
  Widget build(BuildContext context) => ListView(children: [
        Padding(
          padding: const EdgeInsets.all(32),
          child: Text(text, textAlign: TextAlign.center, style: TextStyle(color: Colors.grey.shade600)),
        ),
      ]);
}

class Section extends StatelessWidget {
  final String title;
  final List<Widget> children;
  final Widget? trailing;
  const Section(this.title, this.children, {super.key, this.trailing});
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
        child: Card(
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 4, 8, 4),
                child: Row(children: [
                  Expanded(child: Text(title, style: Theme.of(context).textTheme.titleMedium)),
                  ?trailing,
                ]),
              ),
              ...children,
            ]),
          ),
        ),
      );
}

class CommentResult {
  final String comment;
  CommentResult(this.comment);
}

/// Диалог «Подтвердить/Отклонить с комментарием». null — нажали «Отмена».
Future<CommentResult?> askComment(BuildContext context, String title, String okText,
    {String hint = 'Комментарий (необязательно)', bool required = false}) {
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
        TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Отмена')),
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
  const NumberField(this.controller, this.label, {super.key, this.signed = false, this.suffix});
  @override
  Widget build(BuildContext context) => TextFormField(
        controller: controller,
        keyboardType: TextInputType.numberWithOptions(decimal: true, signed: signed),
        decoration: InputDecoration(labelText: label, suffixText: suffix),
        validator: (v) => (v == null || v.trim().isEmpty)
            ? null
            : (Dec.tryParse(v) == null ? 'Введите число' : null),
      );
}

String? numOrNull(TextEditingController c) {
  final d = Dec.tryParse(c.text);
  return d?.toApi();
}
