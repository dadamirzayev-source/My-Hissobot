import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import '../widgets.dart';
import 'catalog.dart';

/// Добавление и редактирование товара: фото, цена, валюта, закупочная цена (видите только вы).
class ProductEdit extends StatefulWidget {
  final int? id;
  const ProductEdit({super.key, this.id});
  @override
  State<ProductEdit> createState() => _ProductEditState();
}

class _ProductEditState extends State<ProductEdit> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _sku = TextEditingController();
  final _unit = TextEditingController(text: 'шт');
  final _price = TextEditingController();
  final _cost = TextEditingController();
  final _desc = TextEditingController();
  String _currency = 'USD';
  int? _category;
  bool _active = true;
  String? _photoUrl;
  XFile? _newPhoto;
  List _cats = [];
  bool _loading = true;
  bool _busy = false;
  bool _changed = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final cats = await guard<dynamic>(context, () => Api.i.get('/api/categories'));
    dynamic p;
    if (widget.id != null && mounted) p = await guard<dynamic>(context, () => Api.i.get('/api/products/${widget.id}'));
    if (!mounted) return;
    setState(() {
      _cats = cats ?? [];
      if (p != null) {
        _name.text = p['name'];
        _sku.text = p['sku'] ?? '';
        _unit.text = p['unit'];
        _price.text = p['price'];
        _cost.text = p['cost_price'] ?? '';
        _desc.text = p['description'] ?? '';
        _currency = p['currency'];
        _category = p['category_id'];
        _active = p['is_active'];
        _photoUrl = p['photo_url'];
      }
      _loading = false;
    });
  }

  Future<void> _addCategory() async {
    final c = await askComment(context, 'Новая категория', 'Добавить', hint: 'Название', required: true);
    if (c == null || !mounted) return;
    final r = await guard(context, () => Api.i.post('/api/categories', {'name': c.comment}));
    if (r != null) {
      setState(() {
        _cats = [..._cats, r];
        _category = r['id'];
      });
    }
  }

  Future<void> _pick(ImageSource src) async {
    final f = await ImagePicker().pickImage(source: src, maxWidth: 1600, imageQuality: 85);
    if (f != null) setState(() => _newPhoto = f);
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _busy = true);
    final body = {
      'name': _name.text,
      'sku': _sku.text,
      'unit': _unit.text,
      'price': numOrNull(_price) ?? '0',
      'currency': _currency,
      'cost_price': numOrNull(_cost),
      'description': _desc.text,
      'category_id': _category,
      'is_active': _active,
    };
    final p = await guard(context, () => widget.id == null
        ? Api.i.post('/api/products', body)
        : Api.i.patch('/api/products/${widget.id}', body));
    if (p != null && _newPhoto != null && mounted) {
      final name = _newPhoto!.name.toLowerCase();
      final type = name.endsWith('.png') ? 'image/png' : (name.endsWith('.webp') ? 'image/webp' : 'image/jpeg');
      await guard(context, () => Api.i.upload('/api/products/${p['id']}/photo', _newPhoto!.path, type));
    }
    if (!mounted) return;
    setState(() => _busy = false);
    if (p != null) {
      _changed = true;
      Navigator.pop(context, true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: true,
      onPopInvokedWithResult: (_, _) {},
      child: GlowScaffold(
        appBar: AppBar(title: Text(widget.id == null ? 'Новый товар' : 'Товар'), actions: [
          IconButton(onPressed: _busy ? null : _save, icon: const Icon(Icons.check)),
        ]),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : Form(
                key: _form,
                child: ListView(padding: const EdgeInsets.all(16), children: [
                  Center(
                    child: _newPhoto != null
                        ? const Column(children: [Icon(Icons.image, size: 64), Text('Новое фото выбрано')])
                        : ProductThumb(_photoUrl, size: 140),
                  ),
                  Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                    TextButton.icon(onPressed: () => _pick(ImageSource.camera), icon: const Icon(Icons.photo_camera), label: const Text('Снять')),
                    TextButton.icon(onPressed: () => _pick(ImageSource.gallery), icon: const Icon(Icons.photo_library), label: const Text('Галерея')),
                  ]),
                  TextFormField(
                    controller: _name,
                    decoration: const InputDecoration(labelText: 'Название'),
                    validator: (v) => (v == null || v.trim().isEmpty) ? 'Укажите название' : null,
                  ),
                  Row(children: [
                    Expanded(
                      child: DropdownButtonFormField<int?>(
                        initialValue: _category,
                        decoration: const InputDecoration(labelText: 'Категория'),
                        items: [
                          const DropdownMenuItem(value: null, child: Text('Без категории')),
                          for (final c in _cats) DropdownMenuItem(value: c['id'] as int, child: Text(c['name'])),
                        ],
                        onChanged: (v) => setState(() => _category = v),
                      ),
                    ),
                    IconButton(onPressed: _addCategory, icon: const Icon(Icons.add)),
                  ]),
                  Row(children: [
                    Expanded(flex: 2, child: NumberField(_price, 'Цена продажи')),
                    const SizedBox(width: 12),
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        initialValue: _currency,
                        decoration: const InputDecoration(labelText: 'Валюта'),
                        items: const [
                          DropdownMenuItem(value: 'USD', child: Text('USD')),
                          DropdownMenuItem(value: 'UZS', child: Text('UZS')),
                        ],
                        onChanged: (v) => setState(() => _currency = v ?? 'USD'),
                      ),
                    ),
                  ]),
                  NumberField(_cost, 'Себестоимость (закупка + карго), видите только вы', suffix: _currency),
                  Row(children: [
                    Expanded(child: TextFormField(controller: _sku, decoration: const InputDecoration(labelText: 'Артикул'))),
                    const SizedBox(width: 12),
                    Expanded(child: TextFormField(controller: _unit, decoration: const InputDecoration(labelText: 'Ед. изм.'))),
                  ]),
                  TextFormField(controller: _desc, maxLines: 3, minLines: 1, decoration: const InputDecoration(labelText: 'Описание')),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Показывать в каталоге'),
                    value: _active,
                    onChanged: (v) => setState(() => _active = v),
                  ),
                  const SizedBox(height: 8),
                  const Text('Остаток меняется только во вкладке «Склад» (пополнение с записью в журнал). '
                      'Новая цена не меняет уже сделанные передачи.', style: TextStyle(color: AppColors.muted)),
                  const SizedBox(height: 16),
                  FilledButton(onPressed: _busy ? null : _save, child: const Padding(
                      padding: EdgeInsets.all(12), child: Text('Сохранить'))),
                  if (_changed) const SizedBox.shrink(),
                ]),
              ),
      ),
    );
  }
}
