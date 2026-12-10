import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import '../format.dart';
import '../widgets.dart';
import 'catalog.dart';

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
        title: Text(restock ? 'Пополнить: ${p['name']}' : 'Корректировка: ${p['name']}'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          NumberField(q, restock ? 'Сколько пришло' : 'Изменение (+ или −)', signed: !restock, suffix: p['unit']),
          TextField(controller: c, decoration: InputDecoration(labelText: restock ? 'Комментарий (партия, поставщик)' : 'Причина (обязательно)')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Отмена')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Записать')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    final r = await guard(context, () => Api.i.post(restock ? '/api/stock/restock' : '/api/stock/adjust',
        {'product_id': p['id'], 'qty': numOrNull(q) ?? '', 'comment': c.text}));
    if (r != null && mounted) {
      showOk(context, 'Записано в журнал склада');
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
                  decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Поиск товара'),
                  onChanged: (v) => setState(() => _q = v.toLowerCase()),
                ),
              ),
              IconButton(
                tooltip: 'Журнал склада',
                icon: const Icon(Icons.history),
                onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const JournalScreen())),
              ),
            ]),
          ),
          if (list.isEmpty) const Padding(padding: EdgeInsets.all(24), child: Text('Товаров нет. Добавьте их в каталоге', textAlign: TextAlign.center)),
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
                    subtitle: Text('На складе ${qty(p['stock'])} · в резерве ${qty(p['reserved'])} · '
                        'можно передать ${qty(p['available'])} · у клиентов ${qty(p['at_clients'])} ${p['unit']}'),
                  ),
                  Row(mainAxisAlignment: MainAxisAlignment.end, children: [
                    TextButton(
                      onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => JournalScreen(product: p))),
                      child: const Text('Журнал'),
                    ),
                    TextButton(onPressed: () => _move(p, false), child: const Text('Корректировка')),
                    FilledButton.tonal(onPressed: () => _move(p, true), child: const Text('Пополнить')),
                  ]),
                ]),
              ),
            ),
        ]);
      },
    );
  }
}

const _kinds = {'restock': 'Пополнение', 'transfer': 'Передача клиенту', 'return': 'Возврат от клиента', 'adjustment': 'Корректировка'};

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
      appBar: AppBar(title: Text(widget.product != null ? 'Журнал: ${widget.product!['name']}' : 'Журнал склада')),
      body: Loader(
        future: _f,
        onRefresh: () async {
          setState(() => _f = _load());
          await _f;
        },
        builder: (data) {
          final list = data as List;
          if (list.isEmpty) return const Empty('Записей нет');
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
