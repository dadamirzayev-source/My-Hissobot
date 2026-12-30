import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../dec.dart';
import '../format.dart';
import '../l10n.dart';
import '../theme.dart';
import '../widgets.dart';

/// Раздел «Инвестиции»: проекты, в которые вы вложили деньги. С долгами клиентов не смешивается.
class InvestmentsScreen extends StatefulWidget {
  const InvestmentsScreen({super.key});
  @override
  State<InvestmentsScreen> createState() => _InvestmentsScreenState();
}

const _muted = TextStyle(color: AppColors.muted, fontSize: 13);

String usd(Object? v) => v == null ? '—' : money(v, 'USD');

Map<String, (String, Color)> get _statuses => {
      'active': (tr('активный', 'faol'), AppColors.accentLight),
      'done': (tr('завершён', 'yakunlangan'), AppColors.green),
      'loss': (tr('убыток', 'zarar'), AppColors.red),
    };

Widget _chip(String status) {
  final s = _statuses[status] ?? (status, AppColors.muted);
  return Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
    decoration: BoxDecoration(
        color: s.$2.withValues(alpha: 0.14), borderRadius: BorderRadius.circular(10), border: Border.all(color: s.$2.withValues(alpha: 0.4))),
    child: Text(s.$1, style: TextStyle(color: s.$2, fontSize: 12, fontWeight: FontWeight.w700)),
  );
}

Widget _stat(String label, String value, Color color) => Expanded(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(label, style: _muted),
        const SizedBox(height: 2),
        FittedBox(fit: BoxFit.scaleDown, child: Text(value, style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800, color: color))),
      ]),
    );

double _progress(Map t) {
  final inv = Dec.tryParse(t['invested_usd']?.toString() ?? '');
  final ret = Dec.tryParse(t['returned_usd']?.toString() ?? '');
  if (inv == null || ret == null || !inv.isPositive) return 0;
  return (double.parse(ret.toApi()) / double.parse(inv.toApi())).clamp(0, 1).toDouble();
}

String _sub(Map p) => [
      if ((p['partner'] ?? '').toString().isNotEmpty) tr('Партнёр: ${p['partner']}', 'Hamkor: ${p['partner']}'),
      if (p['share_pct'] != null) tr('доля ${qty(p['share_pct'])}%', 'ulush ${qty(p['share_pct'])}%'),
    ].join(' · ');

class _InvestmentsScreenState extends State<InvestmentsScreen> {
  late Future<dynamic> _f = Api.i.get('/api/investments');
  bool _archive = false;

  Future<void> _refresh() async {
    setState(() => _f = Api.i.get('/api/investments'));
    await _f;
  }

  Future<void> _open(int id) async {
    await Navigator.push(context, MaterialPageRoute(builder: (_) => InvestmentCard(id)));
    _refresh();
  }

  Future<void> _new() async {
    final p = await editInvestment(context, null);
    if (p != null && mounted) {
      await _refresh();
      if (mounted) await _open(p['id']);
    }
  }

  Widget _project(Map p) {
    final t = p['totals'] as Map;
    final left = Dec.tryParse(t['left_usd']?.toString() ?? '');
    final sub = _sub(p);
    return InkWell(
      onTap: () => _open(p['id']),
      child: Container(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
        decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: AppColors.divider))),
        child: Row(children: [
          const IconTile(Icons.rocket_launch_outlined, size: 44),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Expanded(child: Text(p['name'], style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600))),
                _chip(p['status']),
              ]),
              if (sub.isNotEmpty) ...[const SizedBox(height: 2), Text(sub, style: _muted)],
              const SizedBox(height: 6),
              ClipRRect(
                borderRadius: BorderRadius.circular(4),
                child: LinearProgressIndicator(value: _progress(t), minHeight: 6, backgroundColor: AppColors.divider, color: AppColors.green),
              ),
              const SizedBox(height: 4),
              Text(
                [
                  tr('вложено ${usd(t['invested_usd'])}', 'kiritilgan ${usd(t['invested_usd'])}'),
                  tr('вернулось ${usd(t['returned_usd'])}', 'qaytgan ${usd(t['returned_usd'])}'),
                  if (left != null && left.isPositive) tr('осталось ${usd(t['left_usd'])}', 'qoldi ${usd(t['left_usd'])}') else tr('окупился ✓', 'o‘zini oqladi ✓'),
                ].join(' · '),
                style: _muted,
              ),
            ]),
          ),
        ]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      appBar: AppBar(title: Text(tr('Инвестиции', 'Investitsiyalar'))),
      body: Loader(
        future: _f,
        onRefresh: _refresh,
        builder: (d) {
          final t = d['totals'] as Map;
          final projects = (d['projects'] as List).cast<Map>();
          final active = projects.where((p) => p['status'] == 'active').toList();
          final closed = projects.where((p) => p['status'] != 'active').toList();
          return ListView(padding: const EdgeInsets.only(bottom: 24), children: [
            GlassCard(
              padding: const EdgeInsets.all(18),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  _stat(tr('Вложено всего', 'Jami kiritilgan'), usd(t['invested_usd']), AppColors.text),
                  _stat(tr('Вернулось', 'Qaytgan'), usd(t['returned_usd']), AppColors.green),
                ]),
                const SizedBox(height: 12),
                Row(children: [
                  _stat(tr('Ещё в проектах', 'Hali loyihalarda'), usd(t['left_usd']), AppColors.orange),
                  _stat(tr('Прибыль', 'Foyda'), usd(t['profit_usd']), AppColors.green),
                ]),
                if (d['rate'] != null) ...[
                  const SizedBox(height: 8),
                  Text(tr('Сумы пересчитаны в \$ по курсу ЦБ', 'So‘mlar MB kursi bo‘yicha \$ ga o‘tkazilgan'), style: _muted),
                ],
              ]),
            ),
            if (active.isEmpty)
              Padding(
                padding: const EdgeInsets.all(20),
                child: Text(tr('Активных проектов пока нет', 'Faol loyihalar hozircha yo‘q'), textAlign: TextAlign.center),
              )
            else
              GlassCard(padding: EdgeInsets.zero, child: Column(children: [for (final p in active) _project(p)])),
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 4, 12, 0),
              child: FilledButton.icon(
                onPressed: _new,
                icon: const Icon(Icons.add),
                label: Padding(padding: const EdgeInsets.all(12), child: Text(tr('Новый проект', 'Yangi loyiha'))),
              ),
            ),
            if (closed.isNotEmpty) ...[
              Padding(
                padding: const EdgeInsets.fromLTRB(12, 10, 12, 0),
                child: OutlinedButton(
                  onPressed: () => setState(() => _archive = !_archive),
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Text(tr('Архив: завершённые и убыточные · ${closed.length}', 'Arxiv: yakunlangan va zarar · ${closed.length}')),
                  ),
                ),
              ),
              if (_archive) GlassCard(padding: EdgeInsets.zero, child: Column(children: [for (final p in closed) _project(p)])),
            ],
          ]);
        },
      ),
    );
  }
}

/// Новый проект (p == null) или изменить. Возвращает сохранённый проект.
Future<Map?> editInvestment(BuildContext context, Map? p) {
  final name = TextEditingController(text: p?['name'] ?? '');
  final partner = TextEditingController(text: p?['partner'] ?? '');
  final share = TextEditingController(text: p?['share_pct'] != null ? qty(p!['share_pct']) : '');
  final note = TextEditingController(text: p?['note'] ?? '');
  DateTime? started = p?['started_on'] != null ? DateTime.tryParse(p!['started_on']) : DateTime.now();
  return showDialog<Map>(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, set) => AlertDialog(
        title: Text(p == null ? tr('Новый проект', 'Yangi loyiha') : tr('Изменить проект', 'Loyihani o‘zgartirish')),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            TextField(controller: name, autofocus: p == null, decoration: InputDecoration(labelText: tr('Название', 'Nomi'))),
            TextField(controller: partner, decoration: InputDecoration(labelText: tr('Партнёр (необязательно)', 'Hamkor (ixtiyoriy)'))),
            NumberField(share, tr('Ваша доля, % (необязательно)', 'Ulushingiz, % (ixtiyoriy)'), suffix: '%'),
            _DateField(label: tr('Дата начала', 'Boshlangan sana'), value: started, onChanged: (d) => set(() => started = d)),
            TextField(controller: note, decoration: InputDecoration(labelText: tr('Заметка', 'Eslatma'))),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: Text(tr('Отмена', 'Bekor'))),
          FilledButton(
            onPressed: () async {
              final body = {
                'name': name.text,
                'partner': partner.text,
                'share_pct': share.text.trim().replaceAll(',', '.'),
                'started_on': started == null ? null : _iso(started!),
                'note': note.text,
              };
              final r = await guard(ctx, () => p == null ? Api.i.post('/api/investments', body) : Api.i.patch('/api/investments/${p['id']}', body));
              if (r != null && ctx.mounted) Navigator.pop(ctx, r);
            },
            child: Text(tr('Сохранить', 'Saqlash')),
          ),
        ],
      ),
    ),
  );
}

String _iso(DateTime d) => '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
String _ddmm(String iso, {bool year = false}) {
  final d = DateTime.tryParse(iso);
  if (d == null) return iso;
  final s = '${d.day.toString().padLeft(2, '0')}.${d.month.toString().padLeft(2, '0')}';
  return year ? '$s.${d.year}' : s;
}

class _DateField extends StatelessWidget {
  final String label;
  final DateTime? value;
  final ValueChanged<DateTime> onChanged;
  const _DateField({required this.label, required this.value, required this.onChanged});
  @override
  Widget build(BuildContext context) => InkWell(
        onTap: () async {
          final d = await showDatePicker(
              context: context, initialDate: value ?? DateTime.now(), firstDate: DateTime(2015), lastDate: DateTime.now().add(const Duration(days: 365)));
          if (d != null) onChanged(d);
        },
        child: InputDecorator(
          decoration: InputDecoration(labelText: label, suffixIcon: const Icon(Icons.calendar_today, size: 18)),
          child: Text(value == null ? '—' : _ddmm(_iso(value!), year: true)),
        ),
      );
}

/// Карточка проекта.
class InvestmentCard extends StatefulWidget {
  final int id;
  const InvestmentCard(this.id, {super.key});
  @override
  State<InvestmentCard> createState() => _InvestmentCardState();
}

class _InvestmentCardState extends State<InvestmentCard> {
  late Future<dynamic> _f = _load();
  Map? _p;

  Future<dynamic> _load() async {
    final d = await Api.i.get('/api/investments/${widget.id}');
    if (mounted) setState(() => _p = d);
    return d;
  }

  Future<void> _refresh() async {
    setState(() => _f = _load());
    await _f;
  }

  Future<void> _entry({required bool got}) async {
    final amount = TextEditingController();
    final comment = TextEditingController();
    var cur = 'USD';
    var manual = false;
    var kind = got ? 'return' : 'in';
    DateTime date = DateTime.now();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, set) => AlertDialog(
          title: Text(got ? tr('Получил от проекта', 'Loyihadan oldim') : tr('Вложил в проект', 'Loyihaga kiritdim')),
          content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              if (got) ...[
                SegmentedButton<String>(
                  showSelectedIcon: false,
                  segments: [
                    ButtonSegment(value: 'return', label: Text(tr('Возврат вложенного', 'Kiritilgan qaytdi'))),
                    ButtonSegment(value: 'profit', label: Text(tr('Прибыль', 'Foyda'))),
                  ],
                  selected: {kind},
                  onSelectionChanged: (v) => set(() => kind = v.first),
                ),
                const SizedBox(height: 6),
                Text(
                    tr('Возврат уменьшает «осталось вернуть». Прибыль — то, что вы заработали сверху.',
                        'Qaytish «qaytishi kerak»ni kamaytiradi. Foyda — ustidan topganingiz.'),
                    style: _muted),
                const SizedBox(height: 10),
              ],
              currencyPicker(cur, (v) => set(() {
                    cur = v;
                    manual = true;
                  })),
              NumberField(amount, tr('Сумма', 'Summa'), suffix: curLabel[cur], onChanged: (t) {
                final g = guessCurrency(t);
                if (!manual && g != null && g != cur) set(() => cur = g);
              }),
              _DateField(label: tr('Дата', 'Sana'), value: date, onChanged: (d) => set(() => date = d)),
              TextField(controller: comment, decoration: InputDecoration(labelText: tr('Комментарий', 'Izoh'))),
            ]),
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
    final r = await guard(context, () => Api.i.post('/api/investments/${widget.id}/entries', {
          'kind': kind,
          'amount': numOrNull(amount) ?? '',
          'currency': cur,
          'on_date': _iso(date),
          'comment': comment.text,
        }));
    if (r != null && mounted) {
      showOk(context, tr('Записано', 'Yozildi'));
      _refresh();
    }
  }

  Future<void> _deleteEntry(Map e) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(tr('Удалить запись?', 'Yozuvni o‘chirasizmi?')),
        content: Text('${_kindName(e['kind'])} · ${money(e['amount'], e['currency'])} · ${_ddmm(e['on_date'], year: true)}'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(tr('Отмена', 'Bekor'))),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(tr('Удалить', 'O‘chirish'))),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    if (await guard(context, () => Api.i.delete('/api/investments/${widget.id}/entries/${e['id']}')) != null) _refresh();
  }

  static String _kindName(String k) => switch (k) {
        'in' => tr('Вложил', 'Kiritdim'),
        'return' => tr('Возврат вложенного', 'Kiritilgan qaytdi'),
        _ => tr('Прибыль', 'Foyda'),
      };

  Future<void> _menu(String v) async {
    if (_p == null) return;
    if (v == 'edit') {
      if (await editInvestment(context, _p) != null) _refresh();
    } else {
      if (await guard(context, () => Api.i.patch('/api/investments/${widget.id}', {'status': v})) != null) _refresh();
    }
  }

  Widget _row(Map e) {
    final out = e['kind'] == 'in';
    final color = out ? AppColors.orange : AppColors.green;
    final sub = [_ddmm(e['on_date']), if ((e['comment'] ?? '').toString().isNotEmpty) e['comment']].join(' · ');
    return InkWell(
      onLongPress: () => _deleteEntry(e),
      child: Container(
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
        decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: AppColors.divider))),
        child: Row(children: [
          IconTile(out ? Icons.north_east : (e['kind'] == 'return' ? Icons.undo_rounded : Icons.savings_outlined), size: 40),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(_kindName(e['kind']), style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
              Text(sub, maxLines: 1, overflow: TextOverflow.ellipsis, style: _muted),
            ]),
          ),
          const SizedBox(width: 8),
          Text(money(e['amount'], e['currency']), style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: color)),
        ]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      appBar: AppBar(
        title: Text(_p?['name'] ?? tr('Проект', 'Loyiha')),
        actions: [
          PopupMenuButton<String>(
            onSelected: _menu,
            itemBuilder: (_) => [
              PopupMenuItem(value: 'edit', child: Text(tr('Изменить', 'O‘zgartirish'))),
              if (_p?['status'] != 'active') PopupMenuItem(value: 'active', child: Text(tr('Снова активный', 'Yana faol'))),
              if (_p?['status'] != 'done') PopupMenuItem(value: 'done', child: Text(tr('Завершён', 'Yakunlangan'))),
              if (_p?['status'] != 'loss') PopupMenuItem(value: 'loss', child: Text(tr('Убыток', 'Zarar'))),
            ],
          ),
        ],
      ),
      body: Loader(
        future: _f,
        onRefresh: _refresh,
        builder: (p) {
          final t = p['totals'] as Map;
          final left = Dec.tryParse(t['left_usd']?.toString() ?? '');
          final entries = (p['entries'] as List).cast<Map>();
          final head = [
            _sub(p),
            if (p['started_on'] != null) tr('с ${_ddmm(p['started_on'], year: true)}', '${_ddmm(p['started_on'], year: true)} dan'),
          ].where((x) => x.isNotEmpty).join(' · ');
          return ListView(padding: const EdgeInsets.only(bottom: 24), children: [
            GlassCard(
              padding: const EdgeInsets.all(18),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Expanded(child: Text(head, style: _muted)),
                  _chip(p['status']),
                ]),
                const SizedBox(height: 8),
                FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: Alignment.centerLeft,
                  child: Text(
                    left != null && left.isPositive
                        ? tr('Осталось вернуть: ${usd(t['left_usd'])}', 'Qaytishi kerak: ${usd(t['left_usd'])}')
                        : tr('Окупился ✓', 'O‘zini oqladi ✓'),
                    style: TextStyle(fontSize: 26, fontWeight: FontWeight.w900, color: left != null && left.isPositive ? AppColors.orange : AppColors.green),
                  ),
                ),
                const SizedBox(height: 10),
                ClipRRect(
                  borderRadius: BorderRadius.circular(4),
                  child: LinearProgressIndicator(value: _progress(t), minHeight: 8, backgroundColor: AppColors.divider, color: AppColors.green),
                ),
                const SizedBox(height: 12),
                Row(children: [
                  _stat(tr('Вложено', 'Kiritilgan'), usd(t['invested_usd']), AppColors.text),
                  _stat(tr('Возврат', 'Qaytgan'), usd(t['returned_usd']), AppColors.green),
                  _stat(tr('Прибыль', 'Foyda'), usd(t['profit_usd']), AppColors.green),
                ]),
                if ((p['note'] ?? '').toString().isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Text('💬 ${p['note']}', style: _muted),
                ],
              ]),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: Row(children: [
                Expanded(
                  child: FilledButton.icon(
                    onPressed: () => _entry(got: false),
                    icon: const Icon(Icons.north_east),
                    label: Padding(padding: const EdgeInsets.symmetric(vertical: 12), child: Text(tr('Вложил', 'Kiritdim'))),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => _entry(got: true),
                    icon: const Icon(Icons.south_west),
                    label: Padding(padding: const EdgeInsets.symmetric(vertical: 12), child: Text(tr('Получил', 'Oldim'))),
                  ),
                ),
              ]),
            ),
            const SizedBox(height: 8),
            Section(tr('История', 'Tarix'), icon: Icons.history, iconColor: AppColors.green, [
              if (entries.isEmpty) ListTile(title: Text(tr('Пока пусто. Нажмите «Вложил».', 'Hozircha bo‘sh. «Kiritdim» ni bosing.'))),
              for (final e in entries) _row(e),
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 10, 16, 6),
                child: Text(
                    tr('Оранжевая сумма: вы вложили. Зелёная: вам вернулось. Удалить ошибочную запись — долгое нажатие.',
                        'To‘q sariq: siz kiritdingiz. Yashil: sizga qaytdi. Xato yozuvni o‘chirish — uzoq bosing.'),
                    style: _muted),
              ),
            ]),
          ]);
        },
      ),
    );
  }
}
