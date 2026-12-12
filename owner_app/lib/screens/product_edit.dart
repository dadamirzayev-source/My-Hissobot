import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import '../widgets.dart';
import 'catalog.dart';
import '../l10n.dart';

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
  final _unit = TextEditingController(text: tr('шт', 'dona'));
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
    final c = await askComment(context, tr('Новая категория', 'Yangi toifa'), tr('Добавить', 'Qo‘shish'), hint: tr('Название', 'Nomi'), required: true);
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
        appBar: AppBar(title: Text(widget.id == null ? tr('Новый товар', 'Yangi tovar') : tr('Товар', 'Tovar')), actions: [
          IconButton(onPressed: _busy ? null : _save, icon: const Icon(Icons.check)),
        ]),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : Form(
                key: _form,
                child: ListView(padding: const EdgeInsets.all(16), children: [
                  Center(
                    child: _newPhoto != null
                        ? Column(children: [Icon(Icons.image, size: 64), Text(tr('Новое фото выбрано', 'Yangi rasm tanlandi'))])
                        : ProductThumb(_photoUrl, size: 140),
                  ),
                  Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                    TextButton.icon(onPressed: () => _pick(ImageSource.camera), icon: const Icon(Icons.photo_camera), label: Text(tr('Снять', 'Suratga olish'))),
                    TextButton.icon(onPressed: () => _pick(ImageSource.gallery), icon: const Icon(Icons.photo_library), label: Text(tr('Галерея', 'Galereya'))),
                  ]),
                  TextFormField(
                    controller: _name,
                    decoration: InputDecoration(labelText: tr('Название', 'Nomi')),
                    validator: (v) => (v == null || v.trim().isEmpty) ? tr('Укажите название', 'Nomini kiriting') : null,
                  ),
                  Row(children: [
                    Expanded(
                      child: DropdownButtonFormField<int?>(
                        initialValue: _category,
                        decoration: InputDecoration(labelText: tr('Категория', 'Toifa')),
                        items: [
                          DropdownMenuItem(value: null, child: Text(tr('Без категории', 'Toifasiz'))),
                          for (final c in _cats) DropdownMenuItem(value: c['id'] as int, child: Text(c['name'])),
                        ],
                        onChanged: (v) => setState(() => _category = v),
                      ),
                    ),
                    IconButton(onPressed: _addCategory, icon: const Icon(Icons.add)),
                  ]),
                  Row(children: [
                    Expanded(flex: 2, child: NumberField(_price, tr('Цена продажи', 'Sotish narxi'))),
                    const SizedBox(width: 12),
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        initialValue: _currency,
                        decoration: InputDecoration(labelText: tr('Валюта', 'Valyuta')),
                        items: const [
                          DropdownMenuItem(value: 'USD', child: Text(r'$')),
                          DropdownMenuItem(value: 'UZS', child: Text('SUM')),
                        ],
                        onChanged: (v) => setState(() => _currency = v ?? 'USD'),
                      ),
                    ),
                  ]),
                  NumberField(_cost, tr('Себестоимость (закупка + карго), видите только вы', 'Tannarx (xarid + kargo), faqat siz ko‘rasiz'), suffix: _currency),
                  Row(children: [
                    Expanded(child: TextFormField(controller: _sku, decoration: InputDecoration(labelText: tr('Артикул', 'Artikul')))),
                    const SizedBox(width: 12),
                    Expanded(child: TextFormField(controller: _unit, decoration: InputDecoration(labelText: tr('Ед. изм.', 'O‘lchov birligi')))),
                  ]),
                  TextFormField(controller: _desc, maxLines: 3, minLines: 1, decoration: InputDecoration(labelText: tr('Описание', 'Tavsif'))),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(tr('Показывать в каталоге', 'Katalogda ko‘rsatish')),
                    value: _active,
                    onChanged: (v) => setState(() => _active = v),
                  ),
                  const SizedBox(height: 8),
                  Text(tr('Остаток меняется только во вкладке «Склад» (пополнение с записью в журнал). '
                      'Новая цена не меняет уже сделанные передачи.', 'Qoldiq faqat «Ombor» bo‘limida o‘zgaradi (jurnalga yozib to‘ldiriladi). '
                      'Yangi narx avvalgi berishlarni o‘zgartirmaydi.'), style: TextStyle(color: AppColors.muted)),
                  const SizedBox(height: 16),
                  FilledButton(onPressed: _busy ? null : _save, child: Padding(
                      padding: EdgeInsets.all(12), child: Text(tr('Сохранить', 'Saqlash')))),
                  if (_changed) const SizedBox.shrink(),
                ]),
              ),
      ),
    );
  }
}
