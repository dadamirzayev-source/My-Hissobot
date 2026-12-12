import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../dec.dart';
import '../format.dart';
import '../theme.dart';
import '../widgets.dart';
import 'client_card.dart';
import 'requests.dart';
import '../l10n.dart';

String dealName(Map t) => tr('${t['direction'] == 'in' ? 'Покупка' : 'Передача'} №${t['id']}', '${t['direction'] == 'in' ? 'Xarid' : 'Berish'} №${t['id']}');

/// Изменить количество и цену сделки до подтверждения. После этого её снова подтверждает клиент.
Future<bool> editDeal(BuildContext context, Map t) async {
  final items = (t['items'] as List).cast<Map>();
  final q = {for (final i in items) i['id']: TextEditingController(text: qty(i['qty']))};
  final p = {
    for (final i in items)
      i['id']: TextEditingController(text: Dec.parse(i['unit_price']).toApi().replaceAll('.', ',')),
  };
  String? err;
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
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                tr('Изменить: ${dealName(t).toLowerCase()}', 'O‘zgartirish: ${dealName(t)}'),
                style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 4),
              Text(
                tr('После изменения сделку снова подтверждает клиент.', 'O‘zgartirilgandan keyin bitimni mijoz qayta tasdiqlaydi.'),
                style: TextStyle(color: AppColors.muted, fontSize: 13),
              ),
              for (final i in items) ...[
                const SizedBox(height: 12),
                Text(i['product'], style: const TextStyle(fontWeight: FontWeight.w600)),
                const SizedBox(height: 6),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: q[i['id']],
                        keyboardType: TextInputType.number,
                        decoration: InputDecoration(labelText: tr('Количество, шт', 'Soni, dona'), isDense: true),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextField(
                        controller: p[i['id']],
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: InputDecoration(labelText: tr('Цена за шт', 'Bir dona narxi'), isDense: true, suffixText: curLabel[i['currency']]),
                      ),
                    ),
                  ],
                ),
              ],
              if (err != null) ...[const SizedBox(height: 8), Text(err!, style: const TextStyle(color: AppColors.red))],
              const SizedBox(height: 14),
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton(onPressed: () => Navigator.pop(ctx, false), child: Text(tr('Отмена', 'Bekor'))),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: FilledButton(
                      onPressed: () {
                        for (final i in items) {
                          final qq = Dec.tryParse(q[i['id']]!.text);
                          final pp = Dec.tryParse(p[i['id']]!.text);
                          if (qq == null || !qq.isPositive || qq != qq.round(0)) {
                            return set(() => err = tr('«${i['product']}»: количество — целое число больше нуля', '«${i['product']}»: soni — noldan katta butun son'));
                          }
                          if (pp == null || pp.isNegative) return set(() => err = tr('«${i['product']}»: укажите цену', '«${i['product']}»: narxini kiriting'));
                        }
                        Navigator.pop(ctx, true);
                      },
                      child: Text(tr('Сохранить', 'Saqlash')),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    ),
  );
  if (ok != true || !context.mounted) return false;
  final changes = [
    for (final i in items)
      {
        'item_id': i['id'],
        'qty': Dec.parse(q[i['id']]!.text).toApi(),
        'price': Dec.parse(p[i['id']]!.text).round(2).toApi(),
      },
  ];
  final r = await guard(context, () => Api.i.patch('/api/transfers/${t['id']}', {'items': changes}));
  if (r == null || !context.mounted) return false;
  showOk(context, tr('Изменено. Клиент получит сделку на подтверждение', 'O‘zgartirildi. Mijoz bitimni tasdiqlash uchun oladi'));
  return true;
}

Future<bool> decideDeal(BuildContext context, Map t, bool approve) async {
  final c = await askComment(
    context,
    tr('${approve ? 'Подтвердить' : 'Отклонить'} ${dealName(t).toLowerCase()}?', '${dealName(t)}: ${approve ? 'tasdiqlaysizmi' : 'rad etasizmi'}?'),
    approve ? tr('Подтвердить', 'Tasdiqlash') : tr('Отклонить', 'Rad etish'),
  );
  if (c == null || !context.mounted) return false;
  final r = await guard(
    context,
    () => Api.i.post('/api/transfers/${t['id']}/decision', {'approve': approve, 'comment': c.comment}),
  );
  if (r == null || !context.mounted) return false;
  showOk(context, r['changed'] == true ? tr('Готово', 'Tayyor') : (r['message'] ?? tr('Сделка уже обработана', 'Bitim allaqachon ko‘rib chiqilgan')));
  return true;
}

Future<bool> cancelDeal(BuildContext context, Map t) async {
  final c = await askComment(context, tr('Отменить ${dealName(t).toLowerCase()}?', '${dealName(t)} bekor qilinsinmi?'), tr('Отменить', 'Bekor qilish'));
  if (c == null || !context.mounted) return false;
  return await guard(context, () => Api.i.post('/api/transfers/${t['id']}/cancel', {'comment': c.comment})) != null;
}

/// Карточка сделки, которая ждёт подтверждения (вашего или клиента).
class DealCard extends StatelessWidget {
  final Map t;
  final VoidCallback onChanged;
  final bool showClient;
  const DealCard(this.t, {super.key, required this.onChanged, this.showClient = true});

  @override
  Widget build(BuildContext context) {
    final mine = t['awaiting'] == 'owner';
    final totals = <String, Dec>{};
    for (final i in t['items'] as List) {
      totals[i['currency']] = (totals[i['currency']] ?? Dec.zero) + Dec.parse(i['line_total']);
    }
    return GlassCard(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              IconTile(
                t['direction'] == 'in' ? Icons.shopping_cart_rounded : Icons.local_shipping_rounded,
                color: mine ? AppColors.orange : AppColors.accentLight,
                size: 38,
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  '${dealName(t)}${showClient && t['client'] != null ? ' · ${t['client']}' : ''}',
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          for (final i in t['items'] as List)
            Text(
              tr('${i['product']} — ${qty(i['qty'])} шт × ${money(i['unit_price'], i['currency'])} = ${money(i['line_total'], i['currency'])}', '${i['product']} — ${qty(i['qty'])} dona × ${money(i['unit_price'], i['currency'])} = ${money(i['line_total'], i['currency'])}'),
            ),
          Text(
            tr('Итого: ${totals.entries.map((e) => money(e.value.toApi(), e.key)).join(' + ')}', 'Jami: ${totals.entries.map((e) => money(e.value.toApi(), e.key)).join(' + ')}'),
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 4),
          Text(
            mine
                ? (t['created_by'] == 'client'
                      ? (t['direction'] == 'in'
                            ? tr('Клиент отдал вам товар — подтвердите получение', 'Mijoz sizga tovar berdi — olganingizni tasdiqlang')
                            : tr('Клиент пишет, что получил от вас товар — подтвердите', 'Mijoz sizdan tovar olganini yozmoqda — tasdiqlang'))
                      : tr('Клиент изменил сделку — ждёт вашего подтверждения', 'Mijoz bitimni o‘zgartirdi — tasdig‘ingizni kutmoqda'))
                : tr('Ждёт подтверждения клиента', 'Mijoz tasdig‘ini kutmoqda'),
            style: TextStyle(color: mine ? AppColors.orange : AppColors.muted, fontSize: 13),
          ),
          const SizedBox(height: 8),
          Wrap(
            alignment: WrapAlignment.end,
            spacing: 8,
            runSpacing: 4,
            children: [
              TextButton(
                onPressed: () async {
                  if (await editDeal(context, t)) onChanged();
                },
                child: Text(tr('Изменить', 'O‘zgartirish')),
              ),
              if (mine) ...[
                TextButton(
                  onPressed: () async {
                    if (await decideDeal(context, t, false)) onChanged();
                  },
                  child: Text(tr('Отклонить', 'Rad etish')),
                ),
                FilledButton(
                  onPressed: () async {
                    if (await decideDeal(context, t, true)) onChanged();
                  },
                  child: Text(tr('Подтвердить', 'Tasdiqlash')),
                ),
              ] else
                TextButton(
                  onPressed: () async {
                    if (await cancelDeal(context, t)) onChanged();
                  },
                  child: Text(tr('Отменить', 'Bekor qilish')),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

/// «Ждут подтверждения»: что ждёт вас (заявки и правки клиентов) и что ждёт клиентов (ваши сделки).
class WaitingScreen extends StatefulWidget {
  const WaitingScreen({super.key});
  @override
  State<WaitingScreen> createState() => _WaitingScreenState();
}

class _WaitingScreenState extends State<WaitingScreen> {
  late Future<dynamic> _f = _load();

  Future<List> _load() => Future.wait([
    Api.i.get('/api/requests?status=pending'),
    Api.i.get('/api/transfers?status=pending'),
    Api.i.get('/api/payouts?status=pending').then<dynamic>((v) => v, onError: (_) => []),
  ]);

  Future<void> _refresh() async {
    setState(() => _f = _load());
    await _f;
  }

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      appBar: AppBar(title: Text(tr('Ждут подтверждения', 'Tasdiq kutilmoqda'))),
      body: Loader(
        future: _f,
        onRefresh: _refresh,
        builder: (d) {
          final mine = d[0] as List;
          final theirs = (d[1] as List).where((t) => t['awaiting'] != 'owner').toList();
          final payouts = (d[2] as List).where((p) => p['created_by'] != 'client').toList();
          return ListView(
            padding: const EdgeInsets.only(bottom: 24),
            children: [
              _header(tr('Ждут вашего подтверждения (${mine.length})', 'Sizning tasdig‘ingizni kutmoqda (${mine.length})'), AppColors.orange),
              if (mine.isEmpty)
                Padding(
                  padding: EdgeInsets.all(16),
                  child: Text(tr('Ничего нет', 'Hech narsa yo‘q'), textAlign: TextAlign.center),
                ),
              for (final r in mine)
                r['type'] == 'transfer'
                    ? DealCard(r, onChanged: _refresh)
                    : r['type'] == 'payout'
                    ? PayoutCard(r, onChanged: _refresh)
                    : RequestCard(r, onChanged: _refresh),
              _header(tr('Ждут подтверждения клиента (${theirs.length + payouts.length})', 'Mijoz tasdig‘ini kutmoqda (${theirs.length + payouts.length})'), AppColors.accentLight),
              if (theirs.isEmpty && payouts.isEmpty)
                Padding(
                  padding: EdgeInsets.all(16),
                  child: Text(tr('Ничего нет', 'Hech narsa yo‘q'), textAlign: TextAlign.center),
                ),
              for (final t in theirs) DealCard(t, onChanged: _refresh),
              for (final p in payouts) PayoutCard(p, onChanged: _refresh),
            ],
          );
        },
      ),
    );
  }

  Widget _header(String text, Color color) => Padding(
    padding: const EdgeInsets.fromLTRB(20, 16, 20, 4),
    child: Text(
      text,
      style: TextStyle(color: color, fontSize: 16, fontWeight: FontWeight.w700),
    ),
  );
}

/// Список клиентов с долгом (owes=false) или тех, кому должны вы (owes=true). Итог — в долларах по курсу ЦБ.
class DebtScreen extends StatefulWidget {
  final bool owes;
  const DebtScreen({super.key, this.owes = false});
  @override
  State<DebtScreen> createState() => _DebtScreenState();
}

class _DebtScreenState extends State<DebtScreen> {
  late Future<dynamic> _f = _load();

  Future<List> _load() => Future.wait([Api.i.get('/api/clients'), Api.i.get('/api/dashboard')]);

  @override
  Widget build(BuildContext context) {
    final owes = widget.owes;
    return GlowScaffold(
      appBar: AppBar(title: Text(owes ? tr('Вы должны клиентам', 'Siz mijozlarga qarzsiz') : tr('Клиенты должны вам', 'Mijozlar sizga qarz'))),
      body: Loader(
        future: _f,
        onRefresh: () async => setState(() => _f = _load()),
        builder: (d) {
          final rate = d[1]['rate'] == null ? null : Dec.parse(d[1]['rate']['usd_uzs']);
          final hasRate = rate != null && rate.isPositive;
          // сумма «нашей стороны» в валюте: на этом экране — только то, что должны вы (или вам)
          Dec side(Map bal, String cur) {
            final v = Dec.parse(bal[cur]);
            final x = owes ? Dec.zero - v : v;
            return x.isPositive ? x : Dec.zero;
          }

          Dec usdEq(Dec usd, Dec uzs) => hasRate ? usd + uzs.div(rate, 2) : usd;

          final rows = (d[0] as List)
              .where((c) => side(c['balance'], 'USD').isPositive || side(c['balance'], 'UZS').isPositive)
              .toList()
            ..sort((a, b) => usdEq(side(b['balance'], 'USD'), side(b['balance'], 'UZS'))
                .compareTo(usdEq(side(a['balance'], 'USD'), side(a['balance'], 'UZS'))));
          var totUsd = Dec.zero, totUzs = Dec.zero;
          for (final c in rows) {
            totUsd = totUsd + side(c['balance'], 'USD');
            totUzs = totUzs + side(c['balance'], 'UZS');
          }
          final color = owes ? AppColors.orange : AppColors.green;
          Widget big(Dec v, String cur) => Text(money(v.toApi(), cur),
              style: TextStyle(fontSize: 26, fontWeight: FontWeight.w800, color: color));

          return ListView(
            padding: const EdgeInsets.only(bottom: 24),
            children: [
              GlassCard(
                padding: const EdgeInsets.all(16),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(owes ? tr('Всего вы должны клиентам:', 'Jami siz mijozlarga qarzsiz:') : tr('Всего клиенты должны вам:', 'Jami mijozlar sizga qarz:'),
                      style: const TextStyle(color: AppColors.muted, fontSize: 14)),
                  const SizedBox(height: 6),
                  if (totUsd.isPositive) big(totUsd, 'USD'),
                  if (totUzs.isPositive) big(totUzs, 'UZS'),
                  if (!totUsd.isPositive && !totUzs.isPositive) big(Dec.zero, 'USD'),
                  if (hasRate && totUsd.isPositive && totUzs.isPositive) ...[
                    const SizedBox(height: 6),
                    Text(tr('вместе ≈ ${money(usdEq(totUsd, totUzs).toApi(), 'USD')} '
                        '(курс ЦБ: \$1 = ${money(rate.toApi(), 'UZS')})', 'birga ≈ ${money(usdEq(totUsd, totUzs).toApi(), 'USD')} '
                        '(MB kursi: \$1 = ${money(rate.toApi(), 'UZS')})'),
                        style: const TextStyle(color: AppColors.muted, fontSize: 13)),
                  ],
                ]),
              ),
              if (rows.isEmpty)
                Padding(
                  padding: EdgeInsets.all(24),
                  child: Text(tr('Таких клиентов нет', 'Bunday mijozlar yo‘q'), textAlign: TextAlign.center),
                ),
              for (final c in rows) _clientRow(context, c, side, color, hasRate ? rate : null),
            ],
          );
        },
      ),
    );
  }

  Widget _clientRow(BuildContext context, Map c, Dec Function(Map, String) side, Color color, Dec? rate) {
    final bal = c['balance'] as Map;
    final owes = widget.owes;
    final main = [for (final cur in ['USD', 'UZS']) if (side(bal, cur).isPositive) money(side(bal, cur).toApi(), cur)];
    // другая сторона в другой валюте — показываем отдельно, чтобы было видно всю картину
    final other = <String>[];
    for (final cur in ['USD', 'UZS']) {
      final v = Dec.parse(bal[cur]);
      final x = owes ? v : Dec.zero - v;
      if (x.isPositive) other.add(money(x.toApi(), cur));
    }
    return GlassCard(
      margin: const EdgeInsets.fromLTRB(16, 4, 16, 4),
      child: InkWell(
        onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => ClientCard(c['id']))),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(c['name'], style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            Text(tr('${owes ? 'Вы должны' : 'Должен вам'}: ${main.join(' и ')}', '${owes ? 'Siz qarzsiz' : 'Sizga qarz'}: ${main.join(' va ')}'),
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: color)),
            if (other.isNotEmpty)
              Text(tr('${owes ? 'Он должен вам' : 'Вы должны ему'}: ${other.join(' и ')}', '${owes ? 'U sizga qarz' : 'Siz unga qarzsiz'}: ${other.join(' va ')}'),
                  style: const TextStyle(color: AppColors.muted, fontSize: 14)),
            if (other.isNotEmpty && rate != null) ...[
              const SizedBox(height: 6),
              Builder(builder: (_) {
                // итог обеих валют по курсу ЦБ: плюс — клиент должен вам
                final net = Dec.parse(bal['USD']) + Dec.parse(bal['UZS']).div(rate, 2);
                final who = net.isPositive ? tr('он должен вам', 'u sizga qarz') : (net.isNegative ? tr('вы должны ему', 'siz unga qarzsiz') : tr('в расчёте', 'hisob teng'));
                final amt = net.isZero ? '' : ' ≈ ${money((net.isNegative ? Dec.zero - net : net).toApi(), 'USD')}';
                return Text(tr('Итого по курсу ЦБ: $who$amt', 'MB kursi bo‘yicha jami: $who$amt'),
                    style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600));
              }),
            ],
          ]),
        ),
      ),
    );
  }
}

/// «Отдал деньги», которое ждёт клиента: можно изменить сумму/валюту или отменить.
class PayoutCard extends StatelessWidget {
  final Map p;
  final VoidCallback onChanged;
  final bool showClient;
  const PayoutCard(this.p, {super.key, required this.onChanged, this.showClient = true});

  Future<void> _edit(BuildContext context) async {
    final amount = TextEditingController(text: Dec.parse(p['amount']).toApi().replaceAll('.', ','));
    final comment = TextEditingController();
    var cur = '${p['currency']}';
    var manual = false;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, set) => AlertDialog(
          title: Text(tr('Изменить «отдал деньги» №${p['id']}', '«Pul berdim» №${p['id']} ni o‘zgartirish')),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              currencyPicker(cur, (v) => set(() {
                    cur = v;
                    manual = true;
                  })),
              NumberField(amount, tr('Сумма', 'Summa'), suffix: curLabel[cur], onChanged: (t) {
                final g = guessCurrency(t);
                if (!manual && g != null && g != cur) set(() => cur = g);
              }),
              TextField(
                controller: comment,
                decoration: InputDecoration(labelText: tr('Комментарий', 'Izoh')),
              ),
              Padding(
                padding: EdgeInsets.only(top: 8),
                child: Text(
                  tr('Клиент получит новую версию и подтвердит её в боте.', 'Mijoz yangi variantni oladi va botda tasdiqlaydi.'),
                  style: TextStyle(color: AppColors.muted, fontSize: 13),
                ),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(tr('Отмена', 'Bekor'))),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(tr('Сохранить', 'Saqlash'))),
          ],
        ),
      ),
    );
    if (ok != true || !context.mounted) return;
    if (!await checkBigUsd(context, {cur: Dec.parse(amount.text)}) || !context.mounted) return;
    final r = await guard(
      context,
      () => Api.i.patch('/api/payouts/${p['id']}', {
        'amount': numOrNull(amount) ?? '',
        'currency': cur,
        'comment': comment.text,
      }),
    );
    if (r != null && context.mounted) {
      showOk(context, tr('Изменено. Клиент получил новую версию', 'O‘zgartirildi. Mijozga yangi variant bordi'));
      onChanged();
    }
  }

  Future<void> _decide(BuildContext context, bool approve) async {
    final cm = await askComment(
      context,
      tr('${approve ? 'Подтвердить' : 'Отклонить'} №${p['id']}?', '№${p['id']}: ${approve ? 'tasdiqlaysizmi' : 'rad etasizmi'}?'),
      approve ? tr('Подтвердить', 'Tasdiqlash') : tr('Отклонить', 'Rad etish'),
    );
    if (cm == null || !context.mounted) return;
    final r = await guard(
      context,
      () => Api.i.post('/api/payouts/${p['id']}/decision', {'approve': approve, 'comment': cm.comment}),
    );
    if (r != null && context.mounted) {
      showOk(context, r['changed'] == true ? tr('Готово', 'Tayyor') : (r['message'] ?? tr('Уже обработано', 'Allaqachon ko‘rib chiqilgan')));
      onChanged();
    }
  }

  Future<void> _cancel(BuildContext context) async {
    final cm = await askComment(context, tr('Отменить «отдал деньги» №${p['id']}?', '«Pul berdim» №${p['id']} bekor qilinsinmi?'), tr('Отменить', 'Bekor qilish'));
    if (cm == null || !context.mounted) return;
    if (await guard(context, () => Api.i.post('/api/payouts/${p['id']}/cancel', {'comment': cm.comment})) != null) {
      onChanged();
    }
  }

  @override
  Widget build(BuildContext context) {
    final byClient = p['created_by'] == 'client';
    return GlassCard(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              IconTile(Icons.outbox_rounded, color: byClient ? AppColors.orange : AppColors.accentLight, size: 38),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  tr('Отдал деньги №${p['id']}${showClient && p['client'] != null ? ' · ${p['client']}' : ''}', 'Pul berdim №${p['id']}${showClient && p['client'] != null ? ' · ${p['client']}' : ''}'),
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(money(p['amount'], p['currency']), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
          if ((p['owner_comment'] ?? '').toString().isNotEmpty) Text('💬 ${p['owner_comment']}'),
          if ((p['client_comment'] ?? '').toString().isNotEmpty) Text(tr('💬 Клиент: ${p['client_comment']}', '💬 Mijoz: ${p['client_comment']}')),
          const SizedBox(height: 4),
          Text(
            byClient ? tr('Клиент пишет, что получил от вас деньги — подтвердите', 'Mijoz sizdan pul olganini yozmoqda — tasdiqlang') : tr('Ждёт подтверждения клиента', 'Mijoz tasdig‘ini kutmoqda'),
            style: TextStyle(color: byClient ? AppColors.orange : AppColors.muted, fontSize: 13),
          ),
          const SizedBox(height: 8),
          Wrap(
            alignment: WrapAlignment.end,
            spacing: 8,
            children: [
              if (byClient) ...[
                TextButton(onPressed: () => _decide(context, false), child: Text(tr('Отклонить', 'Rad etish'))),
                FilledButton(onPressed: () => _decide(context, true), child: Text(tr('Подтвердить', 'Tasdiqlash'))),
              ] else ...[
                TextButton(onPressed: () => _edit(context), child: Text(tr('Изменить', 'O‘zgartirish'))),
                TextButton(onPressed: () => _cancel(context), child: Text(tr('Отменить', 'Bekor qilish'))),
              ],
            ],
          ),
        ],
      ),
    );
  }
}
