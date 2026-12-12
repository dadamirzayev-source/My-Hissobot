import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import '../format.dart';
import '../widgets.dart';
import 'catalog.dart';
import '../l10n.dart';

class StockTab extends StatefulWidget {
  const StockTab({super.key});
  @override
  State<StockTab> createState() => _StockTabState();
}

class _StockTabState extends State<StockTab> {
  late Future<dynamic> _f = Api.i.get('/api/stock');
  String _q = '';

  Future<void> _refresh() async {
    setState(() => _f = Api.i.get('/api/stock'));
    await _f;
  }

  Future<void> _move(Map p, bool restock) async {
    final q = TextEditingController();
    final c = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(restock ? tr('Пополнить: ${p['name']}', 'To‘ldirish: ${p['name']}') : tr('Корректировка: ${p['name']}', 'Tuzatish: ${p['name']}')),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          NumberField(q, restock ? tr('Сколько пришло', 'Qancha keldi') : tr('Изменение (+ или −)', 'O‘zgarish (+ yoki −)'), signed: !restock, suffix: p['unit']),
          TextField(controller: c, decoration: InputDecoration(labelText: restock ? tr('Комментарий (партия, поставщик)', 'Izoh (partiya, yetkazib beruvchi)') : tr('Причина (обязательно)', 'Sabab (majburiy)'))),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(tr('Отмена', 'Bekor'))),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(tr('Записать', 'Yozish'))),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    final r = await guard(context, () => Api.i.post(restock ? '/api/stock/restock' : '/api/stock/adjust',
        {'product_id': p['id'], 'qty': numOrNull(q) ?? '', 'comment': c.text}));
    if (r != null && mounted) {
      showOk(context, tr('Записано в журнал склада', 'Ombor jurnaliga yozildi'));
      _refresh();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Loader(
      future: _f,
      onRefresh: _refresh,
      builder: (data) {
        final list = (data as List).where((p) => p['name'].toString().toLowerCase().contains(_q)).toList();
        return ListView(padding: const EdgeInsets.only(bottom: 24), children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
            child: Row(children: [
              Expanded(
                child: TextField(
                  decoration: InputDecoration(prefixIcon: Icon(Icons.search), hintText: tr('Поиск товара', 'Tovar qidirish')),
                  onChanged: (v) => setState(() => _q = v.toLowerCase()),
                ),
              ),
              IconButton(
                tooltip: tr('Журнал склада', 'Ombor jurnali'),
                icon: const Icon(Icons.history),
                onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const JournalScreen())),
              ),
            ]),
          ),
          if (list.isEmpty) Padding(padding: EdgeInsets.all(24), child: Text(tr('Товаров нет. Добавьте их в каталоге', 'Tovarlar yo‘q. Ularni katalogga qo‘shing'), textAlign: TextAlign.center)),
          for (final p in list)
            Card(
              margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
              child: Padding(
                padding: const EdgeInsets.all(8),
                child: Column(children: [
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: ProductThumb(p['photo_url']),
                    title: Text(p['name']),
                    subtitle: Text(tr('На складе ${qty(p['stock'])} · в резерве ${qty(p['reserved'])} · '
                        'можно передать ${qty(p['available'])} · у клиентов ${qty(p['at_clients'])} ${p['unit']}', 'Omborda ${qty(p['stock'])} · zaxirada ${qty(p['reserved'])} · '
                        'berish mumkin ${qty(p['available'])} · mijozlarda ${qty(p['at_clients'])} ${p['unit']}')),
                  ),
                  Row(mainAxisAlignment: MainAxisAlignment.end, children: [
                    TextButton(
                      onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => JournalScreen(product: p))),
                      child: Text(tr('Журнал', 'Jurnal')),
                    ),
                    TextButton(onPressed: () => _move(p, false), child: Text(tr('Корректировка', 'Tuzatish'))),
                    FilledButton.tonal(onPressed: () => _move(p, true), child: Text(tr('Пополнить', 'To‘ldirish'))),
                  ]),
                ]),
              ),
            ),
        ]);
      },
    );
  }
}

Map<String, String> get _kinds => {'restock': tr('Пополнение', 'To‘ldirish'), 'transfer': tr('Передача клиенту', 'Mijozga berish'), 'return': tr('Возврат от клиента', 'Mijozdan qaytarish'), 'adjustment': tr('Корректировка', 'Tuzatish')};

class JournalScreen extends StatefulWidget {
  final Map? product;
  const JournalScreen({super.key, this.product});
  @override
  State<JournalScreen> createState() => _JournalScreenState();
}

class _JournalScreenState extends State<JournalScreen> {
  late Future<dynamic> _f = _load();
  Future<dynamic> _load() =>
      Api.i.get('/api/stock/movements${widget.product != null ? '?product_id=${widget.product!['id']}' : ''}');

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      appBar: AppBar(title: Text(widget.product != null ? tr('Журнал: ${widget.product!['name']}', 'Jurnal: ${widget.product!['name']}') : tr('Журнал склада', 'Ombor jurnali'))),
      body: Loader(
        future: _f,
        onRefresh: () async {
          setState(() => _f = _load());
          await _f;
        },
        builder: (data) {
          final list = data as List;
          if (list.isEmpty) return Empty(tr('Записей нет', 'Yozuvlar yo‘q'));
          return ListView.separated(
            itemCount: list.length,
            separatorBuilder: (_, _) => const Divider(height: 1),
            itemBuilder: (_, i) {
              final m = list[i];
              final plus = !m['qty_change'].toString().startsWith('-');
              return ListTile(
                title: Text('${_kinds[m['kind']] ?? m['kind']}${widget.product == null ? ' · ${m['product']}' : ''}'),
                subtitle: Text([dateTime(m['created_at']), if ((m['comment'] ?? '').toString().isNotEmpty) m['comment']].join(' · ')),
                trailing: Text('${plus ? '+' : ''}${qty(m['qty_change'])}',
                    style: TextStyle(fontSize: 16, color: plus ? AppColors.green : AppColors.red)),
              );
            },
          );
        },
      ),
    );
  }
}
