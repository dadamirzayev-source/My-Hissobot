import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';

import '../api.dart';
import '../theme.dart';
import '../dec.dart';
import '../format.dart';
import '../widgets.dart';
import 'clients.dart';
import 'correct.dart';
import 'deals.dart';
import 'receipt.dart';
import 'requests.dart';
import 'transfer.dart';
import '../l10n.dart';

/// Карточка клиента: баланс, товары на руках, ожидающие заявки, история с комментариями.
class ClientCard extends StatefulWidget {
  final int id;
  const ClientCard(this.id, {super.key});
  @override
  State<ClientCard> createState() => _ClientCardState();
}

class _ClientCardState extends State<ClientCard> {
  late Future<dynamic> _f = _load();
  Map? _client;

  Future<dynamic> _load() async {
    final d = await Api.i.get('/api/clients/${widget.id}');
    if (mounted) setState(() => _client = d['client']); // имя клиента в заголовке
    return d;
  }

  Future<void> _refresh() async {
    setState(() => _f = _load());
    await _f;
  }

  Future<void> _invite() async {
    final r = await guard(context, () => Api.i.post('/api/clients/${widget.id}/invite'));
    if (r == null || !mounted) return;
    final link = r['link'] ?? 'start=inv_${r['token']}';
    void copy(BuildContext ctx) {
      Clipboard.setData(ClipboardData(text: link));
      Navigator.pop(ctx);
      showOk(context, tr('Ссылка скопирована', 'Havola nusxalandi'));
    }

    await showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(tr('Приглашение в Telegram', 'Telegramga taklif')),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              tr(
                'Отправьте эту ссылку клиенту. Она одноразовая и действует 7 дней.',
                'Bu havolani mijozga yuboring. U bir martalik va 7 kun amal qiladi.',
              ),
            ),
            const SizedBox(height: 12),
            // ссылка в рамке; нажатие по ней тоже копирует
            InkWell(
              borderRadius: BorderRadius.circular(14),
              onTap: () => copy(ctx),
              child: Container(
                padding: const EdgeInsets.fromLTRB(14, 10, 6, 10),
                decoration: BoxDecoration(
                  color: const Color(0x990B1834),
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: AppColors.cardBorder),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(link, style: const TextStyle(fontWeight: FontWeight.w600)),
                    ),
                    const Icon(Icons.copy_rounded, color: AppColors.accentLight),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
            FilledButton.icon(
              onPressed: () => copy(ctx),
              icon: const Icon(Icons.copy_rounded),
              label: Padding(padding: EdgeInsets.all(10), child: Text(tr('Копировать ссылку', 'Havolani nusxalash'))),
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: () {
                Navigator.pop(ctx);
                SharePlus.instance.share(ShareParams(text: tr('Nano Energy — подключитесь к учёту: $link', 'Nano Energy — hisobga ulaning: $link')));
              },
              icon: const Icon(Icons.send_rounded),
              label: Padding(padding: EdgeInsets.all(10), child: Text(tr('Отправить в Telegram', 'Telegramda yuborish'))),
            ),
          ],
        ),
        actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: Text(tr('Закрыть', 'Yopish')))],
      ),
    );
  }

  Future<void> _recordPayment({bool payout = false}) async {
    final amount = TextEditingController();
    final comment = TextEditingController();
    var cur = 'USD';
    var manual = false; // валюту выбрали сами — по сумме больше не переключаем
    XFile? receipt; // фото чека (необязательно)
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, set) => AlertDialog(
          title: Text(payout ? tr('Выдать деньги клиенту', 'Mijozga pul berish') : tr('Принять оплату', 'To‘lov qabul qilish')),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              currencyPicker(
                cur,
                (v) => set(() {
                  cur = v;
                  manual = true;
                }),
              ),
              NumberField(
                amount,
                tr('Сумма', 'Summa'),
                suffix: curLabel[cur],
                onChanged: (t) {
                  final g = guessCurrency(t);
                  if (!manual && g != null && g != cur) set(() => cur = g);
                },
              ),
              if (payout)
                Padding(
                  padding: EdgeInsets.only(top: 8),
                  child: Text(
                    tr('Записывается сразу. Клиент получит уведомление с остатком.', 'Darhol yoziladi. Mijozga qoldiq bilan xabar boradi.'),
                    style: TextStyle(color: AppColors.muted, fontSize: 13),
                  ),
                ),
              TextField(
                controller: comment,
                decoration: InputDecoration(labelText: tr('Комментарий', 'Izoh')),
              ),
              const SizedBox(height: 12),
              receiptPicker(receipt, (f) => set(() => receipt = f)),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(tr('Отмена', 'Bekor'))),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(tr('Записать', 'Yozish'))),
          ],
        ),
      ),
    );
    if (ok != true || !mounted) return;
    if (!await checkBigUsd(context, {cur: Dec.parse(amount.text)}) || !mounted) return;
    final r = await guard(
      context,
      () => Api.i.post('/api/clients/${widget.id}/${payout ? 'payouts' : 'payments'}', {
        'amount': numOrNull(amount) ?? '',
        'currency': cur,
        'comment': comment.text,
      }),
    );
    if (r != null && receipt != null && mounted) {
      await guard(context, () => Api.i.upload('/api/${payout ? 'payouts' : 'payments'}/${r['id']}/receipt', receipt!.path, 'image/jpeg'));
    }
    if (r != null && mounted) {
      showOk(
        context,
        payout
            ? tr('Записано. Клиент получил уведомление', 'Yozildi. Mijozga xabar bordi')
            : tr('Оплата записана. Клиент получил уведомление', 'To‘lov yozildi. Mijozga xabar bordi'),
      );
      _refresh();
    }
  }

  Future<void> _menu(String v) async {
    if (v == 'edit' && _client != null) {
      if (await editClient(context, _client) != null) _refresh();
    } else if (v == 'unlink') {
      final c = await askComment(
        context,
        tr('Отвязать Telegram клиента?', 'Mijozning Telegramini uzasizmi?'),
        tr('Отвязать', 'Uzish'),
        hint: tr('Причина (необязательно)', 'Sabab (ixtiyoriy)'),
      );
      if (c == null || !mounted) return;
      if (await guard(context, () => Api.i.post('/api/clients/${widget.id}/unlink')) != null) _refresh();
    } else if (v == 'regular' || v == 'one_time') {
      if (await guard(context, () => Api.i.patch('/api/clients/${widget.id}', {'kind': v})) != null && mounted) {
        showOk(context, v == 'regular' ? tr('Теперь это постоянный клиент', 'Endi bu doimiy mijoz') : tr('Клиент переведён в разовые', 'Mijoz bir martaliklarga o‘tkazildi'));
        _refresh();
      }
    } else if (v == 'archive' && _client != null) {
      if (await guard(context, () => Api.i.patch('/api/clients/${widget.id}', {'archived': !(_client!['archived'] as bool)})) != null) {
        _refresh();
      }
    }
  }

  // ---------- баланс ----------

  Widget _balanceCard(Map c, Map bal, Object? totalUsd, Map? rate) {
    final total = totalUsd == null ? null : Dec.parse(totalUsd.toString());
    final linked = c['telegram_linked'] == true;
    Widget totalLine;
    if (total == null) {
      totalLine = Text(
        tr('Курс ЦБ недоступен — итог в долларах посчитать нельзя', 'MB kursi yo‘q — dollardagi jami hisoblanmadi'),
        style: const TextStyle(color: AppColors.muted),
      );
    } else if (total.isPositive) {
      totalLine = _bigTotal(tr('Долг клиента', 'Mijoz qarzi'), money(total.toApi(), 'USD'), AppColors.green);
    } else if (total.isNegative) {
      totalLine = _bigTotal(tr('Ваш долг клиенту', 'Sizning qarzingiz'), money((Dec.zero - total).toApi(), 'USD'), AppColors.orange);
    } else {
      totalLine = _bigTotal(tr('Расчёт закрыт', 'Hisob teng'), r'$0,00', AppColors.text);
    }
    final rows = <Widget>[
      for (final cur in ['USD', 'UZS'])
        if (!Dec.parse(bal[cur]?.toString()).isZero) _curRow(cur, Dec.parse(bal[cur]?.toString())),
    ];
    return GlassCard(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const IconTile(Icons.account_balance_wallet_outlined, size: 44),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(tr('Баланс клиента', 'Mijoz balansi'), style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
                    if (rate != null)
                      Text(
                        tr(
                          'Итоговый баланс по курсу ЦБ: ${money(rate['usd_uzs'], 'USD').substring(1)}',
                          'MB kursi bo‘yicha jami balans: ${money(rate['usd_uzs'], 'USD').substring(1)}',
                        ),
                        style: const TextStyle(color: AppColors.muted, fontSize: 13),
                      ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          totalLine,
          const Divider(height: 24),
          if (rows.isEmpty) Text(tr('Долгов нет', 'Qarz yo‘q'), style: const TextStyle(color: AppColors.muted)) else ...rows,
          const Divider(height: 24),
          if ((c['phone'] ?? '').toString().isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Row(
                children: [
                  const Icon(Icons.phone, color: AppColors.accentLight),
                  const SizedBox(width: 14),
                  Text(c['phone'], style: const TextStyle(fontSize: 16)),
                ],
              ),
            ),
          Row(
            children: [
              Icon(linked ? Icons.check_circle : Icons.link_off, color: linked ? AppColors.green : AppColors.muted),
              const SizedBox(width: 14),
              Expanded(
                child: Text(
                  linked
                      ? tr(
                          'Telegram: подключён${c['telegram_username'] != null ? ' (@${c['telegram_username']})' : ''}',
                          'Telegram: ulangan${c['telegram_username'] != null ? ' (@${c['telegram_username']})' : ''}',
                        )
                      : tr('Telegram не подключён', 'Telegram ulanmagan'),
                  style: const TextStyle(fontSize: 16),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              Expanded(
                child: _action(
                  Icons.local_shipping_outlined,
                  tr('Передать товар', 'Tovar berish'),
                  filled: true,
                  onTap: () async {
                    final done = await Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => TransferScreen(clientId: c['id'], clientName: c['name']),
                      ),
                    );
                    if (done == true) _refresh();
                  },
                ),
              ),
              const SizedBox(width: 10),
              Expanded(child: _action(Icons.account_balance_wallet_outlined, tr('Принять оплату', 'To‘lov qabul qilish'), onTap: _recordPayment)),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: _action(
                  Icons.shopping_cart_outlined,
                  tr('Принять товар от клиента', 'Mijozdan tovar qabul qilish'),
                  onTap: () async {
                    final done = await Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => TransferScreen(clientId: c['id'], clientName: c['name'], purchase: true),
                      ),
                    );
                    if (done == true) _refresh();
                  },
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _action(
                  Icons.volunteer_activism_outlined,
                  tr('Выдать деньги клиенту', 'Mijozga pul berish'),
                  onTap: () => _recordPayment(payout: true),
                ),
              ),
            ],
          ),
          if (!linked) ...[const SizedBox(height: 10), _action(Icons.send, tr('Пригласить в Telegram', 'Telegramga taklif qilish'), onTap: _invite)],
        ],
      ),
    );
  }

/// Карточка разового клиента: долг, за что, «Принять оплату» и «Сделать постоянным».
  Widget _oneTimeCard(Map c, Map bal) {
    final parts = <String>[];
    var weOwe = false;
    for (final k in ['USD', 'UZS']) {
      final v = Dec.parse(bal[k]?.toString());
      if (v.isZero) continue;
      if (v.isNegative) weOwe = true;
      parts.add(money((v.isNegative ? Dec.zero - v : v).toApi(), k));
    }
    final phone = (c['phone'] ?? '').toString();
    final note = (c['note'] ?? '').toString();
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      GlassCard(
        padding: const EdgeInsets.all(18),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text([tr('Разовый клиент', 'Bir martalik mijoz'), if (phone.isNotEmpty) '📞 $phone'].join(' · '),
              style: const TextStyle(color: AppColors.muted, fontSize: 14)),
          const SizedBox(height: 6),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(
              parts.isEmpty
                  ? tr('Всё оплачено', 'Hammasi to‘langan')
                  : '${weOwe ? tr('Вы должны', 'Siz qarzsiz') : tr('Долг', 'Qarz')}: ${parts.join(' + ')}',
              style: TextStyle(fontSize: 30, fontWeight: FontWeight.w900, color: parts.isEmpty ? AppColors.text : (weOwe ? AppColors.orange : AppColors.green)),
            ),
          ),
          if ((c['what'] ?? '').toString().isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(tr('За что: ${c['what']}', 'Nima uchun: ${c['what']}'), style: const TextStyle(fontSize: 15)),
          ],
          if (note.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text('💬 $note', style: const TextStyle(color: AppColors.muted)),
          ],
        ]),
      ),
      Padding(
        padding: const EdgeInsets.fromLTRB(12, 0, 12, 0),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          _action(Icons.account_balance_wallet_outlined, tr('Принять оплату', 'To‘lov qabul qilish'), filled: true, onTap: _recordPayment),
          const SizedBox(height: 10),
          Row(children: [
            Expanded(
              child: _action(Icons.local_shipping_outlined, tr('Ещё товар', 'Yana tovar'), onTap: () async {
                final done = await Navigator.push(context, MaterialPageRoute(builder: (_) => TransferScreen(clientId: c['id'], clientName: c['name'])));
                if (done == true) _refresh();
              }),
            ),
            const SizedBox(width: 10),
            Expanded(child: _action(Icons.star_outline, tr('Сделать постоянным', 'Doimiy qilish'), onTap: () => _menu('regular'))),
          ]),
          const SizedBox(height: 4),
        ]),
      ),
    ]);
  }

  Widget _bigTotal(String label, String amount, Color color) => FittedBox(
    fit: BoxFit.scaleDown,
    alignment: Alignment.centerLeft,
    child: Text(
      '$label: $amount',
      style: TextStyle(fontSize: 28, fontWeight: FontWeight.w900, color: color),
    ),
  );

  Widget _curRow(String cur, Dec v) {
    final owes = v.isPositive; // плюс — клиент должен вам
    final amount = money((owes ? v : Dec.zero - v).toApi(), cur);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        children: [
          Container(
            width: 60,
            padding: const EdgeInsets.symmetric(vertical: 5),
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: (cur == 'USD' ? AppColors.accent : AppColors.purple).withValues(alpha: 0.25),
              borderRadius: BorderRadius.circular(20),
            ),
            child: Text(
              cur,
              style: TextStyle(fontWeight: FontWeight.w800, color: cur == 'USD' ? AppColors.accentLight : AppColors.purple),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Text.rich(
              TextSpan(
                children: [
                  TextSpan(
                    text: owes ? tr('Клиент должен вам: ', 'Mijoz sizga qarz: ') : tr('Ваш долг клиенту: ', 'Sizning qarzingiz: '),
                    style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
                  ),
                  TextSpan(
                    text: amount,
                    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _action(IconData icon, String label, {required VoidCallback onTap, bool filled = false}) {
    final child = Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(icon, size: 24),
          const SizedBox(width: 10),
          Flexible(
            child: Text(
              label,
              textAlign: TextAlign.center,
              style: const TextStyle(fontWeight: FontWeight.w700, height: 1.15),
            ),
          ),
        ],
      ),
    );
    final shape = RoundedRectangleBorder(borderRadius: BorderRadius.circular(18));
    return filled
        ? FilledButton(
            onPressed: onTap,
            style: FilledButton.styleFrom(shape: shape, padding: const EdgeInsets.symmetric(horizontal: 10)),
            child: child,
          )
        : OutlinedButton(
            onPressed: onTap,
            style: OutlinedButton.styleFrom(shape: shape, padding: const EdgeInsets.symmetric(horizontal: 10)),
            child: child,
          );
  }

  // ---------- история ----------

  /// Одна строка на операцию: события истории про одну и ту же запись склеиваем
  /// (дата — когда создана, статус — какой сейчас). События без записи — как есть.
  static List<Map> _ops(List history) {
    final out = <Map>[];
    final byRef = <String, Map>{};
    for (final e in history.reversed) {
      // от старых к новым
      final ref = e['ref_type'] != null && e['ref_id'] != null ? '${e['ref_type']}:${e['ref_id']}' : null;
      if (ref == null || e['amount'] == null) {
        if (ref == null) out.add(e);
        continue;
      }
      final op = byRef[ref];
      final note = (e['comment'] ?? '').toString().trim();
      if (op == null) {
        final m = Map.of(e);
        m['comments'] = <(String, String)>[if (note.isNotEmpty) (e['actor'].toString(), note)];
        byRef[ref] = m;
        out.add(m);
      } else {
        // сумма, статус и чек — последние; дата — первая; комментарии — все по порядку
        op['amount'] = e['amount'];
        op['amount_uz'] = e['amount_uz'];
        op['ref_status'] = e['ref_status'];
        op['has_receipt'] = e['has_receipt'];
        final list = op['comments'] as List<(String, String)>;
        if (note.isNotEmpty && !list.any((c) => c.$2 == note)) list.add((e['actor'].toString(), note));
      }
    }
    return out.reversed.toList();
  }

  static String? _opTitle(Map e) {
    switch (e['ref_type']) {
      case 'transfer':
        return e['direction'] == 'in' ? tr('Приём товара', 'Tovar qabul qilish') : tr('Выдача товара', 'Tovar berish');
      case 'payment':
        return tr('Оплата от клиента', 'Mijozdan to‘lov');
      case 'payout':
        return tr('Выдача денег', 'Pul berish');
      case 'return':
        return tr('Возврат товара', 'Tovar qaytarish');
    }
    return null;
  }

  static IconData _opIcon(Map e) {
    switch (e['ref_type']) {
      case 'transfer':
        return e['direction'] == 'in' ? Icons.shopping_cart_outlined : Icons.inventory_2_outlined;
      case 'payment':
        return Icons.payments_outlined;
      case 'payout':
        return Icons.volunteer_activism_outlined;
      case 'return':
        return Icons.assignment_return_outlined;
    }
    return e['actor'] == 'client' ? Icons.person_outline : Icons.storefront_outlined;
  }

  /// Зелёная сумма — вы получили (оплата, товар от клиента, возврат), оранжевая — вы отдали.
  static bool _received(Map e) => e['ref_type'] == 'payment' || e['ref_type'] == 'return' || (e['ref_type'] == 'transfer' && e['direction'] == 'in');

  static (String, IconData?, Color)? _status(Map e) {
    switch (e['ref_status']) {
      case 'confirmed':
      case 'approved':
        return (tr('Подтверждено', 'Tasdiqlangan'), Icons.check, AppColors.green);
      case 'pending':
        return (tr('Ждёт', 'Kutilmoqda'), Icons.circle, AppColors.orange);
      case 'rejected':
        return (tr('Отклонено', 'Rad etilgan'), Icons.close, AppColors.red);
      case 'cancelled':
        return (tr('Отменено', 'Bekor qilingan'), Icons.close, AppColors.muted);
    }
    return null;
  }

  static String _short(String? iso) {
    final d = iso == null ? null : DateTime.tryParse(iso)?.toLocal();
    if (d == null) return '';
    String two(int v) => v.toString().padLeft(2, '0');
    return '${two(d.day)}.${two(d.month)}, ${two(d.hour)}:${two(d.minute)}';
  }

  Widget _historyRow(Map e) {
    final title = _opTitle(e);
    final st = _status(e);
    final dead = e['ref_status'] == 'cancelled' || e['ref_status'] == 'rejected';
    final ok = e['ref_status'] == 'confirmed' || e['ref_status'] == 'approved';
    final fixable = ok && const {'transfer', 'payment', 'payout'}.contains(e['ref_type']);
    final amount = tr(e['amount'] ?? '', e['amount_uz'] ?? e['amount'] ?? '');
    final comment = (e['comment'] ?? '').toString();
    // комментарии операции — отдельными строками под ней, целиком
    final comments = (e['comments'] as List<(String, String)>?) ?? [if (comment.isNotEmpty) (e['actor'].toString(), comment)];
    final line2 = [if (title != null) '№${e['ref_id']}', _short(e['created_at'])].join(' · ');
    final amountColor = dead ? AppColors.muted : (_received(e) ? AppColors.green : AppColors.orange);
    return InkWell(
      onTap: fixable
          ? () async {
              if (await correctRecord(context, e['ref_type'], e['ref_id'])) _refresh();
            }
          : null,
      child: Container(
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
        decoration: const BoxDecoration(
          border: Border(bottom: BorderSide(color: AppColors.divider)),
        ),
        child: Row(
          children: [
            IconTile(_opIcon(e), color: e['actor'] == 'client' && title == null ? AppColors.purple : AppColors.accentLight, size: 40),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          title ?? tr(e['text'], e['text_uz'] ?? e['text']),
                          maxLines: title == null ? 2 : 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: dead ? AppColors.muted : AppColors.text),
                        ),
                      ),
                      if (amount.isNotEmpty) ...[
                        const SizedBox(width: 8),
                        ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: 170),
                          child: FittedBox(
                            fit: BoxFit.scaleDown,
                            alignment: Alignment.centerRight,
                            child: Text(
                              amount,
                              maxLines: 1,
                              style: TextStyle(
                                fontSize: 16,
                                fontWeight: FontWeight.w800,
                                color: amountColor,
                                decoration: dead ? TextDecoration.lineThrough : null,
                                decorationColor: AppColors.muted,
                              ),
                            ),
                          ),
                        ),
                      ],
                    ],
                  ),
                  const SizedBox(height: 2),
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          line2,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(color: AppColors.muted, fontSize: 13),
                        ),
                      ),
                      if (e['has_receipt'] == true) ...[
                        const SizedBox(width: 6),
                        InkWell(
                          borderRadius: BorderRadius.circular(8),
                          onTap: () => showReceipt(context, e['ref_type'], e['ref_id']),
                          child: const Padding(
                            padding: EdgeInsets.all(2),
                            child: Icon(Icons.receipt_long, size: 18, color: AppColors.accentLight),
                          ),
                        ),
                      ],
                      if (st != null) ...[
                        const SizedBox(width: 8),
                        if (st.$2 != null) Icon(st.$2, size: st.$2 == Icons.circle ? 8 : 14, color: st.$3),
                        const SizedBox(width: 4),
                        Text(
                          st.$1,
                          style: TextStyle(color: st.$3, fontSize: 13, fontWeight: FontWeight.w600),
                        ),
                      ],
                    ],
                  ),
                  for (final c in comments)
                    Padding(
                      padding: const EdgeInsets.only(top: 3),
                      child: Text(
                        '💬 ${c.$1 == 'client' ? tr('Клиент', 'Mijoz') : tr('Вы', 'Siz')}: ${c.$2}',
                        maxLines: 4,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(color: AppColors.text, fontSize: 13, fontStyle: FontStyle.italic),
                      ),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      appBar: AppBar(
        title: Text(_client?['name'] ?? tr('Клиент', 'Mijoz')),
        actions: [
          PopupMenuButton<String>(
            onSelected: _menu,
            itemBuilder: (_) => [
              PopupMenuItem(value: 'edit', child: Text(tr('Изменить', 'O‘zgartirish'))),
              if (_client?['telegram_linked'] == true) PopupMenuItem(value: 'unlink', child: Text(tr('Отвязать Telegram', 'Telegramni uzish'))),
              if (_client != null)
                _client!['kind'] == 'one_time'
                    ? PopupMenuItem(value: 'regular', child: Text(tr('Сделать постоянным', 'Doimiy qilish')))
                    : PopupMenuItem(value: 'one_time', child: Text(tr('Перевести в разовые', 'Bir martaliklarga o‘tkazish'))),
              PopupMenuItem(
                value: 'archive',
                child: Text(_client?['archived'] == true ? tr('Вернуть из архива', 'Arxivdan qaytarish') : tr('В архив', 'Arxivga')),
              ),
            ],
          ),
        ],
      ),
      body: Loader(
        future: _f,
        onRefresh: _refresh,
        builder: (d) {
          final c = d['client'] as Map;
          final bal = d['balance'] as Map;
          final pend = d['pending'] as Map;
          final history = d['history'] as List;
          return ListView(
            padding: const EdgeInsets.only(bottom: 32),
            children: [
              c['kind'] == 'one_time' ? _oneTimeCard(c, bal) : _balanceCard(c, bal, d['total_usd'], d['rate']),
              for (final p in (pend['payouts'] ?? []) as List) PayoutCard(p, onChanged: _refresh, showClient: false),
              for (final t in pend['transfers']) DealCard(t, onChanged: _refresh, showClient: false),
              for (final p in pend['payments']) RequestCard({...p, 'type': 'payment'}, onChanged: _refresh, showClient: false),
              for (final r in pend['returns']) RequestCard({...r, 'type': 'return'}, onChanged: _refresh, showClient: false),
              Section(tr('История операций', 'Amallar tarixi'), icon: Icons.history, iconColor: AppColors.green, [
                const Divider(height: 16, indent: 16, endIndent: 16),
                if (history.isEmpty) ListTile(dense: true, title: Text(tr('Пока пусто', 'Hozircha bo‘sh'))),
                for (final e in _ops(history)) _historyRow(e),
                if (history.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 10, 16, 4),
                    child: Text.rich(
                      TextSpan(
                        style: const TextStyle(color: AppColors.muted, fontSize: 13),
                        children: [
                          TextSpan(
                            text: tr('Зелёная', 'Yashil'),
                            style: const TextStyle(color: AppColors.green),
                          ),
                          TextSpan(text: tr(' сумма: вы получили. ', ' summa: siz oldingiz. ')),
                          TextSpan(
                            text: tr('Оранжевая', 'To‘q sariq'),
                            style: const TextStyle(color: AppColors.orange),
                          ),
                          TextSpan(text: tr(': вы отдали.', ': siz berdingiz.')),
                        ],
                      ),
                    ),
                  ),
              ]),
            ],
          );
        },
      ),
    );
  }
}
