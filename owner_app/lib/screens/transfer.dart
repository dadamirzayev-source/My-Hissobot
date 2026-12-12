import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../dec.dart';
import '../format.dart';
import '../theme.dart';
import '../widgets.dart';

/// Строка передачи: товар из каталога (productId) или вписанный вручную.
class _Line {
  final int? productId;
  String name;
  String unit;
  String currency;
  Dec qty;
  Dec price;
  final Dec? standard; // стандартная цена каталога (для товара из каталога)
  _Line({this.productId, required this.name, required this.unit, required this.currency,
      required this.qty, required this.price, this.standard});
  Dec get total => (qty * price).round(2);
}

/// Передача товара клиенту (или покупка у клиента, purchase = true).
/// Товар выбирается из каталога (цена подставляется сама: договорная цена клиента или стандартная)
/// или вписывается вручную. Изменённая цена товара из каталога запоминается для этого клиента.
/// Записывается сразу: склад и баланс меняются, клиент получает уведомление в боте.
class TransferScreen extends StatefulWidget {
  final int clientId;
  final String clientName;
  final bool purchase;
  const TransferScreen({super.key, required this.clientId, required this.clientName, this.purchase = false});
  @override
  State<TransferScreen> createState() => _TransferScreenState();
}

class _TransferScreenState extends State<TransferScreen> {
  late Future<dynamic> _f = _load();

  /// Каталог и договорные цены грузятся параллельно. Если цены не загрузились
  /// (например, сервер ещё не обновлён), форма всё равно открывается со стандартными ценами.
  Future<List> _load() async {
    final prices = Api.i
        .get('/api/clients/${widget.clientId}/prices?direction=$_dir')
        .then<dynamic>((v) => v, onError: (_) => <String, dynamic>{});
    final mine = Api.i
        .get('/api/clients/${widget.clientId}/items?direction=$_dir')
        .then<dynamic>((v) => v, onError: (_) => <dynamic>[]);
    final products = await Api.i.get('/api/products');
    return [products, await prices, await mine];
  }
  final _lines = <_Line>[];
  final _comment = TextEditingController();
  String _q = '';
  bool _busy = false;

  String get _dir => widget.purchase ? 'in' : 'out';
  String get _verb => widget.purchase ? 'Покупка' : 'Передача';

  Dec _standard(Map p) {
    if (widget.purchase) {
      final cp = Dec.parse(p['cost_price']?.toString());
      if (cp.isPositive) return cp;
    }
    return Dec.parse(p['price']);
  }

  Dec _reserved(int productId) =>
      _lines.where((l) => l.productId == productId).fold(Dec.zero, (s, l) => s + l.qty);

  /// Окно строки: количество и цена (и название — для товара не из каталога).
  /// preset — товар из личного списка клиента (раньше вписан вручную): название и прошлая цена уже заполнены.
  Future<_Line?> _editLine({Map? product, Dec? agreed, _Line? line, Map? preset}) async {
    final free = product == null && line?.productId == null;
    final name = TextEditingController(text: line?.name ?? preset?['name'] ?? '');
    final last = preset != null ? Dec.parse(preset['price']) : null;
    final qtyC = TextEditingController(text: line != null ? qty(line.qty.toApi()) : '');
    final std = line?.standard ?? (product != null ? _standard(product) : null);
    final priceC = TextEditingController(
        text: (line?.price ?? agreed ?? std ?? last)?.toApi().replaceAll('.', ',') ?? '');
    var cur = line?.currency ?? product?['currency'] ?? preset?['currency'] ?? 'USD';
    var manual = line != null; // при правке строки валюту не трогаем
    String? err;
    final title = line?.name ?? product?['name'] ?? 'Товар не из каталога';
    return showModalBottomSheet<_Line>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      backgroundColor: const Color(0xFF0B1834),
      builder: (ctx) => StatefulBuilder(builder: (ctx, set) {
        void save() {
          final q = Dec.tryParse(qtyC.text);
          final pr = Dec.tryParse(priceC.text);
          if (free && name.text.trim().isEmpty) return set(() => err = 'Напишите название товара');
          if (q == null || !q.isPositive) return set(() => err = 'Укажите количество');
          if (q != q.round(0)) return set(() => err = 'Количество — целое число штук');
          if (pr == null || pr.isNegative) return set(() => err = 'Укажите цену за единицу');
          if (!widget.purchase && product != null) {
            final avail = Dec.parse(product['available']) - _reserved(product['id']) + (line?.qty ?? Dec.zero);
            if (q > avail) return set(() => err = 'На складе можно взять только ${qty(avail.toApi())} ${product['unit']}');
          }
          Navigator.pop(
              ctx,
              _Line(
                productId: line?.productId ?? product?['id'],
                name: free ? name.text.trim() : title,
                unit: free ? 'шт' : (line?.unit ?? product!['unit']),
                currency: cur,
                qty: q,
                price: pr.round(2),
                standard: std,
              ));
        }

        final pr = Dec.tryParse(priceC.text);
        final changed = std != null && pr != null && pr.round(2) != std.round(2);
        const gap = SizedBox(height: 12);
        final qtyField = TextField(
          controller: qtyC,
          autofocus: !free,
          keyboardType: TextInputType.number,
          decoration: const InputDecoration(labelText: 'Количество, шт', isDense: true),
        );
        final priceField = TextField(
          controller: priceC,
          onChanged: (t) => set(() {
            // товар не из каталога: валюта по цене, пока её не выбрали вручную
            final g = guessCurrency(t);
            if (free && !manual && g != null) cur = g;
          }),
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: InputDecoration(labelText: 'Цена за ед.', isDense: true, suffixText: curLabel[cur]),
        );
        // Нижняя панель: поднимается над клавиатурой, всё помещается и прокручивается.
        return Padding(
          padding: EdgeInsets.only(bottom: MediaQuery.of(ctx).viewInsets.bottom),
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              if (!free) ...[
                Text(title, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
                gap,
              ],
              if (free) ...[
                TextField(controller: name, autofocus: line == null, textCapitalization: TextCapitalization.sentences,
                    decoration: const InputDecoration(labelText: 'Наименование', isDense: true)),
                gap,
                Row(mainAxisAlignment: MainAxisAlignment.end, children: [
                  const Text('Валюта:', style: TextStyle(color: AppColors.muted)),
                  const SizedBox(width: 10),
                  currencyPicker(cur, (v) => set(() {
                        cur = v;
                        manual = true;
                      })),
                ]),
                gap,
              ],
              Row(children: [
                Expanded(child: qtyField),
                const SizedBox(width: 10),
                Expanded(child: priceField),
              ]),
              if (std != null) ...[
                const SizedBox(height: 6),
                Text(changed ? 'Эта цена запомнится для клиента (стандартная ${money(std.toApi(), cur)})'
                    : 'Стандартная цена: ${money(std.toApi(), cur)}',
                    style: TextStyle(color: changed ? AppColors.orange : AppColors.muted, fontSize: 13)),
              ],
              if (last != null) ...[
                const SizedBox(height: 6),
                Text('Прошлая цена: ${money(last.toApi(), cur)}',
                    style: const TextStyle(color: AppColors.muted, fontSize: 13)),
              ],
              if (err != null) ...[
                const SizedBox(height: 6),
                Text(err!, style: const TextStyle(color: AppColors.red)),
              ],
              gap,
              Row(children: [
                Expanded(child: OutlinedButton(onPressed: () => Navigator.pop(ctx), child: const Text('Отмена'))),
                const SizedBox(width: 10),
                Expanded(child: FilledButton(onPressed: save, child: Text(line == null ? 'Добавить' : 'Сохранить'))),
              ]),
            ]),
          ),
        );
      }),
    );
  }

  Future<void> _add(Map p, Map agreed) async {
    final a = agreed['${p['id']}'];
    final l = await _editLine(product: p, agreed: a == null ? null : Dec.parse(a));
    if (l != null) setState(() => _lines.add(l));
  }

  Future<void> _addPreset(Map it) async {
    final l = await _editLine(preset: it);
    if (l != null) setState(() => _lines.add(l));
  }

  Future<void> _addFree() async {
    final l = await _editLine();
    if (l != null) setState(() => _lines.add(l));
  }

  Future<void> _edit(int i) async {
    final l = await _editLine(line: _lines[i], product: null);
    if (l != null) setState(() => _lines[i] = l);
  }

  Map<String, Dec> get _totals {
    final t = <String, Dec>{};
    for (final l in _lines) {
      t[l.currency] = (t[l.currency] ?? Dec.zero) + l.total;
    }
    return t;
  }

  Future<void> _send() async {
    if (_lines.isEmpty) {
      showError(context, ApiError('Добавьте хотя бы один товар'));
      return;
    }
    if (!await checkBigUsd(context, _totals) || !mounted) return;
    setState(() => _busy = true);
    final items = [
      for (final l in _lines)
        l.productId != null
            ? {'product_id': l.productId, 'qty': l.qty.toApi(), 'price': l.price.toApi()}
            : {'name': l.name, 'unit': l.unit, 'currency': l.currency, 'qty': l.qty.toApi(), 'price': l.price.toApi()},
    ];
    final r = await guard(context, () => Api.i.post('/api/transfers',
        {'client_id': widget.clientId, 'items': items, 'comment': _comment.text, 'direction': _dir}));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r != null) {
      showOk(context, '$_verb №${r['id']} записана. Клиент получил уведомление');
      Navigator.pop(context, true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      appBar: AppBar(title: Text('${widget.purchase ? 'Купил у' : 'Передать'}: ${widget.clientName}')),
      body: Loader(
        future: _f,
        onRefresh: () async => setState(() => _f = _load()),
        builder: (data) {
          final products = (data[0] as List).where((p) => p['is_active'] != false).toList();
          final agreed = data[1] as Map;
          final mine = (data[2] as List).where((x) => x['name'].toString().toLowerCase().contains(_q)).toList();
          final list = products.where((p) => p['name'].toString().toLowerCase().contains(_q)).toList();
          final totals = _totals;
          return Column(children: [
            Expanded(
              child: ListView(padding: const EdgeInsets.only(bottom: 12), children: [
                if (_lines.isNotEmpty)
                  Section('${widget.purchase ? 'Покупаю' : 'Передаю'} (${_lines.length})', icon: Icons.shopping_basket_outlined, [
                    for (var i = 0; i < _lines.length; i++)
                      ListTile(
                        dense: true,
                        onTap: () => _edit(i),
                        title: Text(_lines[i].name + (_lines[i].productId == null ? ' · не из каталога' : '')),
                        subtitle: Text('${qty(_lines[i].qty.toApi())} ${_lines[i].unit} × '
                            '${money(_lines[i].price.toApi(), _lines[i].currency)} = '
                            '${money(_lines[i].total.toApi(), _lines[i].currency)}'),
                        trailing: IconButton(
                          icon: const Icon(Icons.close_rounded),
                          onPressed: () => setState(() => _lines.removeAt(i)),
                        ),
                      ),
                  ]),
                Padding(
                  padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
                  child: TextField(
                    decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Найти товар в каталоге'),
                    onChanged: (v) => setState(() => _q = v.toLowerCase()),
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
                  child: OutlinedButton.icon(
                    icon: const Icon(Icons.edit_note_rounded),
                    label: const Text('Товара нет в каталоге — вписать вручную'),
                    onPressed: _addFree,
                  ),
                ),
                if (mine.isNotEmpty)
                  Section(widget.purchase ? 'Раньше покупал у этого клиента' : 'Раньше вписывал вручную',
                      icon: Icons.history_rounded, iconColor: AppColors.purple, [
                    for (final it in mine)
                      ListTile(
                        dense: true,
                        onTap: () => _addPreset(it),
                        title: Text(it['name']),
                        subtitle: Text('прошлая цена ${money(it['price'], it['currency'])}'),
                        trailing: const Icon(Icons.add_circle_outline, color: AppColors.accentLight),
                      ),
                  ]),
                if (list.isEmpty)
                  const Padding(padding: EdgeInsets.all(16), child: Text('В каталоге ничего не найдено', textAlign: TextAlign.center)),
                for (final p in list)
                  Builder(builder: (_) {
                    final a = agreed['${p['id']}'];
                    final avail = Dec.parse(p['available']) - _reserved(p['id']);
                    final none = !widget.purchase && !avail.isPositive;
                    return ListTile(
                      enabled: !none,
                      onTap: none ? null : () => _add(p, agreed),
                      title: Text(p['name']),
                      subtitle: Text([
                        a != null ? 'цена клиента ${money(a, p['currency'])}' : money(_standard(p).toApi(), p['currency']),
                        widget.purchase
                            ? 'на складе ${qty(p['stock'])} ${p['unit']}'
                            : (none ? 'нет на складе' : 'можно передать ${qty(avail.toApi())} ${p['unit']}'),
                      ].join(' · ')),
                      trailing: Icon(Icons.add_circle_outline, color: none ? AppColors.muted : AppColors.accentLight),
                    );
                  }),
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
                    onPressed: _busy || _lines.isEmpty ? null : _send,
                    child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Text(widget.purchase ? 'Записать покупку' : 'Записать передачу')),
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
