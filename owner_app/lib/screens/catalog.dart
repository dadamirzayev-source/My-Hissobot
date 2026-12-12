import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import '../format.dart';
import '../widgets.dart';
import 'product_edit.dart';
import '../l10n.dart';

class CatalogTab extends StatefulWidget {
  const CatalogTab({super.key});
  @override
  State<CatalogTab> createState() => _CatalogTabState();
}

class _CatalogTabState extends State<CatalogTab> {
  late Future<dynamic> _f = _load();
  String _q = '';
  int? _cat;
  bool _hidden = false;

  Future<dynamic> _load() async {
    final r = await Future.wait([Api.i.get('/api/categories'), Api.i.get('/api/products?all=true')]);
    return {'cats': r[0], 'products': r[1]};
  }

  Future<void> _refresh() async {
    setState(() => _f = _load());
    await _f;
  }

  Future<void> _open([int? id]) async {
    final changed = await Navigator.push(context, MaterialPageRoute(builder: (_) => ProductEdit(id: id)));
    if (changed == true) _refresh();
  }

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(background: false,
      floatingActionButton: FloatingActionButton(onPressed: () => _open(), child: const Icon(Icons.add)),
      body: Loader(
        future: _f,
        onRefresh: _refresh,
        builder: (d) {
          final cats = d['cats'] as List;
          final list = (d['products'] as List).where((p) {
            if (!_hidden && p['is_active'] != true) return false;
            if (_cat != null && p['category_id'] != _cat) return false;
            return '${p['name']} ${p['sku'] ?? ''}'.toLowerCase().contains(_q);
          }).toList();
          return ListView(padding: const EdgeInsets.only(bottom: 80), children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
              child: TextField(
                decoration: InputDecoration(prefixIcon: Icon(Icons.search), hintText: tr('Поиск товара', 'Tovar qidirish')),
                onChanged: (v) => setState(() => _q = v.toLowerCase()),
              ),
            ),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              child: Row(children: [
                Padding(
                  padding: const EdgeInsets.all(4),
                  child: ChoiceChip(label: Text(tr('Все', 'Hammasi')), selected: _cat == null, onSelected: (_) => setState(() => _cat = null)),
                ),
                for (final c in cats)
                  Padding(
                    padding: const EdgeInsets.all(4),
                    child: ChoiceChip(label: Text(c['name']), selected: _cat == c['id'], onSelected: (_) => setState(() => _cat = c['id'])),
                  ),
                Padding(
                  padding: const EdgeInsets.all(4),
                  child: FilterChip(label: Text(tr('Скрытые', 'Yashirin')), selected: _hidden, onSelected: (v) => setState(() => _hidden = v)),
                ),
              ]),
            ),
            if (list.isEmpty) Padding(padding: EdgeInsets.all(24), child: Text(tr('Товаров нет', 'Tovarlar yo‘q'), textAlign: TextAlign.center)),
            for (final p in list)
              ListTile(
                leading: ProductThumb(p['photo_url']),
                title: Text(p['name'] + (p['is_active'] == true ? '' : tr(' (скрыт)', ' (yashirin)'))),
                subtitle: Text([p['category'], tr('остаток ${qty(p['stock'])} ${p['unit']}', 'qoldiq ${qty(p['stock'])} ${p['unit']}')].whereType<String>().join(' · ')),
                trailing: Text(money(p['price'], p['currency']), style: const TextStyle(fontSize: 16)),
                onTap: () => _open(p['id']),
              ),
          ]);
        },
      ),
    );
  }
}

class ProductThumb extends StatelessWidget {
  final String? url;
  final double size;
  const ProductThumb(this.url, {super.key, this.size = 48});
  @override
  Widget build(BuildContext context) => ClipRRect(
        borderRadius: BorderRadius.circular(6),
        child: SizedBox(
          width: size,
          height: size,
          child: url == null
              ? Container(color: const Color(0xFF14254A), child: const Icon(Icons.image_outlined, color: AppColors.muted))
              : Image.network(Api.i.url(url!), fit: BoxFit.cover,
                  errorBuilder: (_, _, _) => Container(color: const Color(0xFF14254A), child: const Icon(Icons.broken_image))),
        ),
      );
}
