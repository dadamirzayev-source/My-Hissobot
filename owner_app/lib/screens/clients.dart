import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import '../dec.dart';
import '../format.dart';
import '../widgets.dart';
import 'client_card.dart';
import '../l10n.dart';

class ClientsTab extends StatefulWidget {
  const ClientsTab({super.key});
  @override
  State<ClientsTab> createState() => _ClientsTabState();
}

/// Клиенты: вкладки «Постоянные» и «Разовые», поиск по имени и телефону ищет в обеих.
class _ClientsTabState extends State<ClientsTab> {
  late Future<dynamic> _f = Api.i.get('/api/clients');
  String _q = '';
  bool _oneTime = false;
  bool _archive = false;

  Future<void> _refresh() async {
    setState(() => _f = Api.i.get('/api/clients'));
    await _f;
  }

  Future<void> _open(int id) async {
    await Navigator.push(context, MaterialPageRoute(builder: (_) => ClientCard(id)));
    _refresh();
  }

  Future<void> _addRegular() async {
    final saved = await editClient(context, null);
    if (saved != null && mounted) {
      await _refresh();
      if (mounted) await _open(saved['id']);
    }
  }

  Future<void> _addOneTime() async {
    final saved = await Navigator.push<Map>(context, MaterialPageRoute(builder: (_) => const OneTimeDebtScreen()));
    if (saved != null && mounted) {
      await _refresh();
      if (mounted) await _open(saved['id']);
    }
  }

  static bool _isOneTime(Map c) => c['kind'] == 'one_time';
  static bool _hasDebt(Map c) => ['USD', 'UZS'].any((k) => !Dec.parse(c['balance']?[k]?.toString()).isZero);

  static String _short(String? iso) {
    final d = iso == null ? null : DateTime.tryParse(iso)?.toLocal();
    if (d == null) return '';
    String two(int v) => v.toString().padLeft(2, '0');
    return '${two(d.day)}.${two(d.month)}';
  }

  /// Сумма справа: итог в долларах по курсу ЦБ и подпись «должен вам / вы должны / расчёт закрыт».
  Widget _amount(Map c, {bool label = true}) {
    final bal = c['balance'] as Map;
    String text;
    Color color;
    String sub;
    final total = c['total_usd'] == null ? null : Dec.parse(c['total_usd'].toString());
    if (total == null) {
      final lines = ['USD', 'UZS'].where((k) => !Dec.parse(bal[k]?.toString()).isZero).map((k) => balanceText(bal[k], k)).toList();
      return Text(lines.isEmpty ? '0' : lines.join('\n'), textAlign: TextAlign.right, style: const TextStyle(fontWeight: FontWeight.w700));
    }
    if (total.isPositive) {
      text = money(total.toApi(), 'USD');
      color = AppColors.green;
      sub = tr('должен вам', 'sizga qarz');
    } else if (total.isNegative) {
      text = money((Dec.zero - total).toApi(), 'USD');
      color = AppColors.orange;
      sub = tr('вы должны', 'siz qarzsiz');
    } else {
      text = r'$0,00';
      color = AppColors.text;
      sub = tr('расчёт закрыт', 'hisob teng');
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.end, mainAxisSize: MainAxisSize.min, children: [
      Text(text, style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: color)),
      if (label) Text(sub, style: const TextStyle(color: AppColors.muted, fontSize: 13)),
    ]);
  }

  /// Долг разового клиента по валютам: «$150,00» или «1 200 000 сум».
  Widget _oneTimeAmount(Map c) {
    final bal = c['balance'] as Map;
    final parts = <String>[];
    var owes = true;
    for (final k in ['USD', 'UZS']) {
      final v = Dec.parse(bal[k]?.toString());
      if (v.isZero) continue;
      if (v.isNegative) owes = false;
      parts.add(money((v.isNegative ? Dec.zero - v : v).toApi(), k));
    }
    if (parts.isEmpty) return Text(tr('оплачено', 'to‘langan'), style: const TextStyle(color: AppColors.muted));
    return Text(parts.join('\n'),
        textAlign: TextAlign.right, style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: owes ? AppColors.green : AppColors.orange));
  }

  Widget _row(Map c, {bool showKind = false}) {
    final one = _isOneTime(c);
    final name = c['name'].toString();
    final String sub;
    if (one) {
      sub = [if ((c['what'] ?? '').toString().isNotEmpty) c['what'], _short(c['what_at'] ?? c['last_op_at']), if (showKind) tr('разовый', 'bir martalik')]
          .where((x) => x.toString().isNotEmpty)
          .join(' · ');
    } else {
      sub = c['last_op_at'] != null ? tr('Посл. операция ${_short(c['last_op_at'])}', 'Oxirgi amal ${_short(c['last_op_at'])}') : tr('Операций нет', 'Amallar yo‘q');
    }
    return InkWell(
      onTap: () => _open(c['id']),
      child: Container(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
        decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: AppColors.divider))),
        child: Row(children: [
          Container(
            width: 44,
            height: 44,
            alignment: Alignment.center,
            decoration: BoxDecoration(color: AppColors.accent.withValues(alpha: 0.18), borderRadius: BorderRadius.circular(14)),
            child: Text(name.isEmpty ? '?' : name.characters.first.toUpperCase(),
                style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w700, color: AppColors.accentLight)),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Flexible(child: Text(name, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600))),
                if (!one && c['telegram_linked'] != true) ...[
                  const SizedBox(width: 6),
                  const Icon(Icons.link_off, size: 15, color: AppColors.muted),
                ],
              ]),
              const SizedBox(height: 2),
              Text(sub, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: AppColors.muted, fontSize: 13)),
            ]),
          ),
          const SizedBox(width: 8),
          one ? _oneTimeAmount(c) : _amount(c),
        ]),
      ),
    );
  }

  Widget _card(List<Widget> children) => GlassCard(padding: EdgeInsets.zero, child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: children));

  Widget _segment(int regular, int oneTime) => Padding(
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
        child: SizedBox(
          width: double.infinity,
          child: SegmentedButton<bool>(
            showSelectedIcon: false,
            segments: [
              ButtonSegment(value: false, label: Text(tr('Постоянные · $regular', 'Doimiy · $regular'))),
              ButtonSegment(value: true, label: Text(tr('Разовые · $oneTime', 'Bir martalik · $oneTime'))),
            ],
            selected: {_oneTime},
            onSelectionChanged: (v) => setState(() {
              _oneTime = v.first;
              _archive = false;
            }),
          ),
        ),
      );

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      background: false,
      body: Loader(
        future: _f,
        onRefresh: _refresh,
        builder: (data) {
          final all = (data as List).cast<Map>();
          final regular = all.where((c) => !_isOneTime(c)).toList();
          final oneAll = all.where(_isOneTime).toList();
          final oneDebt = oneAll.where(_hasDebt).toList();
          final onePaid = oneAll.where((c) => !_hasDebt(c)).toList();
          final q = _q.trim().toLowerCase();
          final digits = q.replaceAll(RegExp(r'\D'), '');
          bool match(Map c) =>
              c['name'].toString().toLowerCase().contains(q) ||
              (digits.length >= 3 && (c['phone'] ?? '').toString().replaceAll(RegExp(r'\D'), '').contains(digits));

          final children = <Widget>[
            _segment(regular.length, oneDebt.length),
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 10, 12, 4),
              child: TextField(
                decoration: InputDecoration(prefixIcon: const Icon(Icons.search), hintText: tr('Имя или телефон (ищет везде)', 'Ism yoki telefon (hamma joydan)')),
                onChanged: (v) => setState(() => _q = v),
              ),
            ),
          ];

          if (q.isNotEmpty) {
            // поиск — по всем клиентам сразу
            final found = all.where(match).toList();
            children.add(found.isEmpty
                ? Padding(padding: const EdgeInsets.all(24), child: Text(tr('Никого не нашли', 'Hech kim topilmadi'), textAlign: TextAlign.center))
                : _card([for (final c in found) _row(c, showKind: true)]));
          } else if (!_oneTime) {
            children.add(regular.isEmpty
                ? Padding(padding: const EdgeInsets.all(24), child: Text(tr('Постоянных клиентов пока нет', 'Doimiy mijozlar hozircha yo‘q'), textAlign: TextAlign.center))
                : _card([for (final c in regular) _row(c)]));
            children.add(Padding(
              padding: const EdgeInsets.fromLTRB(12, 4, 12, 0),
              child: FilledButton.icon(
                onPressed: _addRegular,
                icon: const Icon(Icons.person_add),
                label: Padding(padding: const EdgeInsets.all(12), child: Text(tr('Постоянный клиент', 'Doimiy mijoz'))),
              ),
            ));
          } else {
            // итог долгов разовых по валютам
            final sums = {'USD': Dec.zero, 'UZS': Dec.zero};
            for (final c in oneDebt) {
              for (final k in sums.keys) {
                final v = Dec.parse(c['balance']?[k]?.toString());
                if (v.isPositive) sums[k] = sums[k]! + v;
              }
            }
            final nonZero = sums.entries.where((e) => !e.value.isZero).toList();
            children.add(GlassCard(
              padding: const EdgeInsets.all(18),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(tr('Разовые должны вам', 'Bir martalik mijozlar qarzi'), style: const TextStyle(color: AppColors.muted)),
                const SizedBox(height: 4),
                if (nonZero.isEmpty)
                  Text(r'$0,00', style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w900))
                else ...[
                  Text(money(nonZero.first.value.toApi(), nonZero.first.key),
                      style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w900, color: AppColors.green)),
                  for (final e in nonZero.skip(1))
                    Text('+ ${money(e.value.toApi(), e.key)}', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: AppColors.green)),
                ],
              ]),
            ));
            children.add(oneDebt.isEmpty
                ? Padding(padding: const EdgeInsets.all(20), child: Text(tr('Разовых долгов нет', 'Bir martalik qarzlar yo‘q'), textAlign: TextAlign.center))
                : _card([for (final c in oneDebt) _row(c)]));
            children.add(Padding(
              padding: const EdgeInsets.fromLTRB(12, 4, 12, 0),
              child: FilledButton.icon(
                onPressed: _addOneTime,
                icon: const Icon(Icons.add),
                label: Padding(padding: const EdgeInsets.all(12), child: Text(tr('Разовый долг', 'Bir martalik qarz'))),
              ),
            ));
            if (onePaid.isNotEmpty) {
              children.add(Padding(
                padding: const EdgeInsets.fromLTRB(12, 10, 12, 0),
                child: OutlinedButton(
                  onPressed: () => setState(() => _archive = !_archive),
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Text(tr('Архив: всё оплатили · ${onePaid.length}', 'Arxiv: hammasi to‘langan · ${onePaid.length}')),
                  ),
                ),
              ));
              if (_archive) children.add(_card([for (final c in onePaid) _row(c)]));
            }
          }
          children.add(const SizedBox(height: 24));
          return ListView(children: children);
        },
      ),
    );
  }
}

/// «Разовый долг»: имя, телефон, что взял, цена, сколько заплатил сразу. Остаток считается сам.
class OneTimeDebtScreen extends StatefulWidget {
  const OneTimeDebtScreen({super.key});
  @override
  State<OneTimeDebtScreen> createState() => _OneTimeDebtScreenState();
}

class _OneTimeDebtScreenState extends State<OneTimeDebtScreen> {
  final _name = TextEditingController();
  final _phone = TextEditingController();
  final _item = TextEditingController();
  final _qty = TextEditingController(text: '1');
  final _price = TextEditingController();
  final _paid = TextEditingController();
  final _comment = TextEditingController();
  String _cur = 'USD';
  bool _manual = false;
  bool _busy = false;

  Dec get _left {
    final q = Dec.tryParse(_qty.text) ?? Dec.zero;
    final p = Dec.tryParse(_price.text) ?? Dec.zero;
    final paid = Dec.tryParse(_paid.text) ?? Dec.zero;
    return q * p - paid;
  }

  Future<void> _save() async {
    if (_name.text.trim().isEmpty) return showError(context, tr('Укажите имя', 'Ismni kiriting'));
    if (_item.text.trim().isEmpty) return showError(context, tr('Напишите, что взял клиент', 'Mijoz nima olganini yozing'));
    if (Dec.tryParse(_price.text) == null) return showError(context, tr('Укажите цену', 'Narxini kiriting'));
    if (!await checkBigUsd(context, {_cur: Dec.parse(_price.text)}) || !mounted) return;
    setState(() => _busy = true);
    final r = await guard(context, () => Api.i.post('/api/clients/one-time', {
          'name': _name.text,
          'phone': _phone.text,
          'item': _item.text,
          'qty': _qty.text.trim().isEmpty ? '1' : _qty.text.trim(),
          'price': numOrNull(_price) ?? '',
          'currency': _cur,
          'paid': numOrNull(_paid) ?? '0',
          'comment': _comment.text,
        }));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      showOk(context, tr('Разовый долг записан', 'Bir martalik qarz yozildi'));
      Navigator.pop(context, r);
    }
  }

  @override
  Widget build(BuildContext context) {
    final left = _left;
    return GlowScaffold(
      appBar: AppBar(title: Text(tr('Разовый долг', 'Bir martalik qarz'))),
      body: ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 32), children: [
        TextField(controller: _name, textCapitalization: TextCapitalization.words, decoration: InputDecoration(labelText: tr('Имя', 'Ism'))),
        const SizedBox(height: 10),
        TextField(controller: _phone, keyboardType: TextInputType.phone, decoration: InputDecoration(labelText: tr('Телефон', 'Telefon'))),
        const SizedBox(height: 10),
        TextField(controller: _item, decoration: InputDecoration(labelText: tr('Что взял (например, Инвертор 5 кВт)', 'Nima oldi (masalan, Invertor 5 kVt)'))),
        const SizedBox(height: 10),
        Row(children: [
          SizedBox(
            width: 90,
            child: NumberField(_qty, tr('Штук', 'Dona'), onChanged: (_) => setState(() {})),
          ),
          const SizedBox(width: 10),
          Expanded(child: currencyPicker(_cur, (v) => setState(() {
                _cur = v;
                _manual = true;
              }))),
        ]),
        const SizedBox(height: 10),
        Row(children: [
          Expanded(
            child: NumberField(_price, tr('Цена за шт', 'Bir dona narxi'), suffix: curLabel[_cur], onChanged: (t) {
              final g = guessCurrency(t);
              setState(() {
                if (!_manual && g != null) _cur = g;
              });
            }),
          ),
          const SizedBox(width: 10),
          Expanded(child: NumberField(_paid, tr('Заплатил сразу', 'Darhol to‘ladi'), suffix: curLabel[_cur], onChanged: (_) => setState(() {}))),
        ]),
        const SizedBox(height: 10),
        TextField(controller: _comment, decoration: InputDecoration(labelText: tr('Комментарий (необязательно)', 'Izoh (ixtiyoriy)'))),
        const SizedBox(height: 16),
        GlassCard(
          margin: EdgeInsets.zero,
          padding: const EdgeInsets.all(18),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(tr('Останется должен', 'Qarz qoladi'), style: const TextStyle(color: AppColors.muted)),
            const SizedBox(height: 4),
            Text(money((left.isNegative ? Dec.zero : left).toApi(), _cur),
                style: TextStyle(fontSize: 30, fontWeight: FontWeight.w900, color: left.isNegative ? AppColors.red : AppColors.green)),
            if (left.isNegative)
              Text(tr('Заплатил больше цены — проверьте суммы', 'Narxdan ko‘p to‘lagan — summalarni tekshiring'), style: const TextStyle(color: AppColors.red)),
          ]),
        ),
        const SizedBox(height: 16),
        FilledButton(
          onPressed: _busy ? null : _save,
          child: Padding(padding: const EdgeInsets.all(14), child: Text(tr('Записать', 'Yozish'))),
        ),
      ]),
    );
  }
}

/// Создать (client == null) или изменить клиента. Возвращает сохранённого клиента.
Future<Map?> editClient(BuildContext context, Map? client) {
  final name = TextEditingController(text: client?['name'] ?? '');
  final phone = TextEditingController(text: client?['phone'] ?? '');
  final note = TextEditingController(text: client?['note'] ?? '');
  return showDialog<Map>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(client == null ? tr('Новый клиент', 'Yangi mijoz') : tr('Изменить клиента', 'Mijozni o‘zgartirish')),
      content: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: name, autofocus: true, decoration: InputDecoration(labelText: tr('Имя', 'Ism'))),
          TextField(controller: phone, keyboardType: TextInputType.phone, decoration: InputDecoration(labelText: tr('Телефон', 'Telefon'))),
          TextField(controller: note, decoration: InputDecoration(labelText: tr('Заметка', 'Eslatma'))),
        ]),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: Text(tr('Отмена', 'Bekor'))),
        FilledButton(
          onPressed: () async {
            final body = {'name': name.text, 'phone': phone.text, 'note': note.text};
            final r = await guard(ctx, () => client == null
                ? Api.i.post('/api/clients', body)
                : Api.i.patch('/api/clients/${client['id']}', body));
            if (r != null && ctx.mounted) Navigator.pop(ctx, r);
          },
          child: Text(tr('Сохранить', 'Saqlash')),
        ),
      ],
    ),
  );
}
