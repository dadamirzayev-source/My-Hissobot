import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import '../dec.dart';
import '../format.dart';
import '../widgets.dart';

/// Передача товара клиенту. Склад и долг изменятся после подтверждения клиентом в боте.
class TransferScreen extends StatefulWidget {
  final int clientId;
  final String clientName;
  const TransferScreen({super.key, required this.clientId, required this.clientName});
  @override
  State<TransferScreen> createState() => _TransferScreenState();
}

class _TransferScreenState extends State<TransferScreen> {
  late final Future<dynamic> _f = Api.i.get('/api/products');
  final Map<int, TextEditingController> _qty = {};
  final _comment = TextEditingController();
  String _q = '';
  bool _busy = false;

  TextEditingController _c(int id) => _qty.putIfAbsent(id, () => TextEditingController()..addListener(() => setState(() {})));

  Map<String, Dec> _totals(List products) {
    final t = <String, Dec>{};
    for (final p in products) {
      final q = Dec.tryParse(_qty[p['id']]?.text);
      if (q == null || !q.isPositive) continue;
      final cur = p['currency'] as String;
      t[cur] = (t[cur] ?? Dec.zero) + (q * Dec.parse(p['price'])).round(2);
    }
    return t;
  }

  Future<void> _send(List products) async {
    final items = <Map>[];
    for (final p in products) {
      final q = Dec.tryParse(_qty[p['id']]?.text);
      if (q != null && q.isPositive) items.add({'product_id': p['id'], 'qty': q.toApi()});
    }
    if (items.isEmpty) {
      showError(context, ApiError('Укажите количество хотя бы у одного товара'));
      return;
    }
    setState(() => _busy = true);
    final r = await guard(context, () => Api.i.post('/api/transfers',
        {'client_id': widget.clientId, 'items': items, 'comment': _comment.text}));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      showOk(context, 'Передача №${r['id']} отправлена клиенту на подтверждение');
      Navigator.pop(context, true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      appBar: AppBar(title: Text('Передать: ${widget.clientName}')),
      body: Loader(
        future: _f,
        onRefresh: () async {},
        builder: (data) {
          final all = (data as List).where((p) => Dec.parse(p['available']).isPositive).toList();
          final list = all.where((p) => p['name'].toString().toLowerCase().contains(_q)).toList();
          final totals = _totals(all);
          return Column(children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
              child: TextField(
                decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Поиск товара'),
                onChanged: (v) => setState(() => _q = v.toLowerCase()),
              ),
            ),
            Expanded(
              child: list.isEmpty
                  ? const Empty('Нет товаров на складе. Сначала пополните склад')
                  : ListView(children: [
                      for (final p in list)
                        ListTile(
                          title: Text(p['name']),
                          subtitle: Text('${money(p['price'], p['currency'])} · можно передать ${qty(p['available'])} ${p['unit']}'),
                          trailing: SizedBox(
                            width: 90,
                            child: TextField(
                              controller: _c(p['id']),
                              keyboardType: const TextInputType.numberWithOptions(decimal: true),
                              decoration: InputDecoration(hintText: '0', suffixText: p['unit']),
                            ),
                          ),
                        ),
                    ]),
            ),
            Padding(
              padding: const EdgeInsets.all(12),
              child: Column(children: [
                TextField(controller: _comment, decoration: const InputDecoration(labelText: 'Комментарий для клиента')),
                const SizedBox(height: 8),
                Text(totals.isEmpty ? 'Ничего не выбрано' : 'Итого: ${totals.entries.map((e) => money(e.value.toApi(), e.key)).join(' + ')}',
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
                const SizedBox(height: 8),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: _busy ? null : () => _send(all),
                    child: const Padding(padding: EdgeInsets.all(12), child: Text('Отправить клиенту на подтверждение')),
                  ),
                ),
              ]),
            ),
          ]);
        },
      ),
    );
  }
}
