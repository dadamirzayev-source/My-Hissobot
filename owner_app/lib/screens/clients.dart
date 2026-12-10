import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import '../format.dart';
import '../widgets.dart';
import 'client_card.dart';

class ClientsTab extends StatefulWidget {
  const ClientsTab({super.key});
  @override
  State<ClientsTab> createState() => _ClientsTabState();
}

class _ClientsTabState extends State<ClientsTab> {
  late Future<dynamic> _f = Api.i.get('/api/clients');
  String _q = '';

  Future<void> _refresh() async {
    setState(() => _f = Api.i.get('/api/clients'));
    await _f;
  }

  Future<void> _add() async {
    final saved = await editClient(context, null);
    if (saved != null && mounted) {
      await _refresh();
      if (!mounted) return;
      await Navigator.push(context, MaterialPageRoute(builder: (_) => ClientCard(saved['id'])));
      _refresh();
    }
  }

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(background: false,
      floatingActionButton: FloatingActionButton(onPressed: _add, child: const Icon(Icons.person_add)),
      body: Column(children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
          child: TextField(
            decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Поиск клиента'),
            onChanged: (v) => setState(() => _q = v.toLowerCase()),
          ),
        ),
        Expanded(
          child: Loader(
            future: _f,
            onRefresh: _refresh,
            builder: (data) {
              final list = (data as List).where((c) => c['name'].toString().toLowerCase().contains(_q)).toList();
              if (list.isEmpty) return const Empty('Клиентов нет.\nНажмите «+», чтобы добавить', icon: Icons.person_add_alt_1);
              return ListView.separated(
                itemCount: list.length,
                separatorBuilder: (_, _) => const Divider(height: 1),
                itemBuilder: (_, i) {
                  final c = list[i];
                  final bal = c['balance'] as Map;
                  final lines = ['USD', 'UZS'].where((k) => bal[k] != '0.00').map((k) => balanceText(bal[k], k));
                  return ListTile(
                    leading: IconTile(c['telegram_linked'] ? Icons.person_rounded : Icons.person_off_outlined,
                        color: c['telegram_linked'] ? AppColors.accentLight : AppColors.muted),
                    title: Text(c['name']),
                    subtitle: Text(lines.isEmpty ? 'Баланс 0' : lines.join(' · ')),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () async {
                      await Navigator.push(context, MaterialPageRoute(builder: (_) => ClientCard(c['id'])));
                      _refresh();
                    },
                  );
                },
              );
            },
          ),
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
      title: Text(client == null ? 'Новый клиент' : 'Изменить клиента'),
      content: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: name, autofocus: true, decoration: const InputDecoration(labelText: 'Имя')),
          TextField(controller: phone, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Телефон')),
          TextField(controller: note, decoration: const InputDecoration(labelText: 'Заметка')),
        ]),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Отмена')),
        FilledButton(
          onPressed: () async {
            final body = {'name': name.text, 'phone': phone.text, 'note': note.text};
            final r = await guard(ctx, () => client == null
                ? Api.i.post('/api/clients', body)
                : Api.i.patch('/api/clients/${client['id']}', body));
            if (r != null && ctx.mounted) Navigator.pop(ctx, r);
          },
          child: const Text('Сохранить'),
        ),
      ],
    ),
  );
}
