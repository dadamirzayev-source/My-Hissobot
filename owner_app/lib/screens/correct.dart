import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../dec.dart';
import '../format.dart';
import '../theme.dart';
import '../widgets.dart';
import '../l10n.dart';

/// Виды записей в истории, которые можно исправить после подтверждения.
const fixableKinds = {
  'transfer_confirmed', 'transfer_corrected',
  'payment_approved', 'payment_recorded', 'payment_corrected',
  'payout_confirmed', 'payout_corrected',
};

String _plain(Object? v) => Dec.parse(v?.toString()).toApi().replaceAll('.', ',');

Widget _curPicker(String cur, void Function(String) onChanged) => currencyPicker(cur, onChanged);

/// Исправить подтверждённую запись (сделку, оплату или «отдал деньги»). Нужен пароль владельца.
/// Возвращает true, если исправлено.
Future<bool> correctRecord(BuildContext context, String refType, int id) async {
  final path = {'transfer': '/api/transfers/$id', 'payment': '/api/payments/$id', 'payout': '/api/payouts/$id'}[refType];
  if (path == null) return false;
  final obj = await guard(context, () => Api.i.get(path));
  if (obj is! Map || !context.mounted) return false;
  final st = obj['status'];
  if (!(st == 'confirmed' || st == 'approved')) {
    showError(context, ApiError(tr('Эта запись ещё не подтверждена — исправлять паролем не нужно', 'Bu yozuv hali tasdiqlanmagan — parol bilan tuzatish shart emas')));
    return false;
  }
  final title = {'transfer': tr('Исправить сделку №$id', 'Bitim №$id ni tuzatish'), 'payment': tr('Исправить оплату №$id', 'To‘lov №$id ni tuzatish'), 'payout': tr('Исправить «отдал деньги» №$id', '«Pul berdim» №$id ni tuzatish')}[refType]!;
  final password = TextEditingController();
  final comment = TextEditingController();
  // деньги
  final amount = TextEditingController(text: _plain(obj['amount']));
  var cur = (obj['currency'] ?? 'USD').toString();
  var manual = false;
  // строки сделки
  final items = refType == 'transfer' ? (obj['items'] as List).cast<Map>() : <Map>[];
  final q = {for (final i in items) i['id']: TextEditingController(text: qty(i['qty']))};
  final p = {for (final i in items) i['id']: TextEditingController(text: _plain(i['unit_price']))};
  final c = {for (final i in items) i['id']: i['currency'].toString()};

  final ok = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    backgroundColor: const Color(0xFF0B1834),
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, set) => Padding(
        padding: EdgeInsets.only(bottom: MediaQuery.of(ctx).viewInsets.bottom),
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Text(title, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
            const SizedBox(height: 4),
            Text(tr('Запись уже подтверждена. Исправление сразу меняет баланс, клиент получит сообщение.', 'Yozuv allaqachon tasdiqlangan. Tuzatish balansni darhol o‘zgartiradi, mijozga xabar boradi.'),
                style: TextStyle(color: AppColors.muted, fontSize: 13)),
            const SizedBox(height: 12),
            if (refType != 'transfer') ...[
              _curPicker(cur, (v) => set(() {
                    cur = v;
                    manual = true;
                  })),
              NumberField(amount, tr('Сумма', 'Summa'), suffix: curLabel[cur], onChanged: (t) {
                final g = guessCurrency(t);
                if (!manual && g != null && g != cur) set(() => cur = g);
              }),
            ],
            for (final i in items) ...[
              const SizedBox(height: 12),
              Text(i['product'], style: const TextStyle(fontWeight: FontWeight.w600)),
              const SizedBox(height: 6),
              _curPicker(c[i['id']]!, (v) => set(() => c[i['id']] = v)),
              Row(children: [
                Expanded(
                  child: TextField(controller: q[i['id']], keyboardType: TextInputType.number,
                      decoration: InputDecoration(labelText: tr('Количество, шт', 'Soni, dona'), isDense: true)),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: TextField(controller: p[i['id']], keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: InputDecoration(labelText: tr('Цена за шт', 'Bir dona narxi'), isDense: true, suffixText: curLabel[c[i['id']]])),
                ),
              ]),
            ],
            const SizedBox(height: 8),
            TextField(controller: comment, decoration: InputDecoration(labelText: tr('Причина исправления', 'Tuzatish sababi'))),
            TextField(controller: password, obscureText: true,
                decoration: InputDecoration(labelText: tr('Ваш пароль', 'Parolingiz'), prefixIcon: Icon(Icons.lock_outline))),
            const SizedBox(height: 14),
            Row(children: [
              Expanded(child: OutlinedButton(onPressed: () => Navigator.pop(ctx, false), child: Text(tr('Отмена', 'Bekor')))),
              const SizedBox(width: 10),
              Expanded(child: FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(tr('Исправить', 'Tuzatish')))),
            ]),
          ]),
        ),
      ),
    ),
  );
  if (ok != true || !context.mounted) return false;
  final Map<String, Object?> body = {'password': password.text, 'comment': comment.text};
  if (refType == 'transfer') {
    body['items'] = [
      for (final i in items)
        {'item_id': i['id'], 'qty': numOrNull(q[i['id']]!), 'price': numOrNull(p[i['id']]!), 'currency': c[i['id']]},
    ];
  } else {
    if (!await checkBigUsd(context, {cur: Dec.parse(amount.text)}) || !context.mounted) return false;
    body['amount'] = numOrNull(amount) ?? '';
    body['currency'] = cur;
  }
  final r = await guard(context, () => Api.i.post('/api/${refType}s/$id/correct', body));
  if (r != null && context.mounted) {
    showOk(context, tr('Исправлено. Клиент получил сообщение', 'Tuzatildi. Mijozga xabar bordi'));
    return true;
  }
  return false;
}
