import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../format.dart';
import '../widgets.dart';

/// Подтверждение или отклонение заявки на оплату/возврат с комментарием.
Future<bool> decideRequest(BuildContext context, Map req, bool approve) async {
  final isPay = req['type'] == 'payment';
  final title = approve
      ? (isPay ? 'Подтвердить оплату №${req['id']}?' : 'Принять возврат №${req['id']}?')
      : (isPay ? 'Отклонить оплату №${req['id']}?' : 'Отклонить возврат №${req['id']}?');
  final c = await askComment(context, title, approve ? 'Подтвердить' : 'Отклонить');
  if (c == null || !context.mounted) return false;
  final path = isPay ? '/api/payments/${req['id']}/decision' : '/api/returns/${req['id']}/decision';
  final r = await guard(context, () => Api.i.post(path, {'approve': approve, 'comment': c.comment}));
  if (r == null || !context.mounted) return false;
  showOk(context, r['changed'] == true ? 'Готово' : (r['message'] ?? 'Заявка уже обработана'));
  return true;
}

class RequestCard extends StatelessWidget {
  final Map req;
  final VoidCallback onChanged;
  final bool showClient;
  const RequestCard(this.req, {super.key, required this.onChanged, this.showClient = true});

  @override
  Widget build(BuildContext context) {
    final isPay = req['type'] == 'payment';
    final pending = req['status'] == 'pending';
    return Card(
      margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Icon(isPay ? Icons.payments_outlined : Icons.undo, size: 20),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                '${isPay ? 'Оплата' : 'Возврат'} №${req['id']}${showClient ? ' · ${req['client']}' : ''}',
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
            ),
            Text(dateTime(req['created_at']), style: TextStyle(color: Colors.grey.shade600, fontSize: 12)),
          ]),
          const SizedBox(height: 6),
          if (isPay)
            Text(money(req['amount'], req['currency']), style: const TextStyle(fontSize: 20))
          else
            for (final i in (req['items'] as List))
              Text('${i['product']} — ${qty(i['qty'])} ${i['unit']} × ${money(i['unit_price'], i['currency'])}'
                  ' = ${money(i['line_total'], i['currency'])}'),
          if ((req['client_comment'] ?? '').toString().isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text('Клиент: «${req['client_comment']}»', style: const TextStyle(fontStyle: FontStyle.italic)),
            ),
          if ((req['owner_comment'] ?? '').toString().isNotEmpty)
            Text('Вы: «${req['owner_comment']}»', style: const TextStyle(fontStyle: FontStyle.italic)),
          if (!pending) Text(statusText[req['status']] ?? req['status'], style: TextStyle(color: Colors.grey.shade700)),
          if (pending)
            Row(mainAxisAlignment: MainAxisAlignment.end, children: [
              TextButton(
                onPressed: () async {
                  if (await decideRequest(context, req, false)) onChanged();
                },
                child: const Text('Отклонить'),
              ),
              const SizedBox(width: 8),
              FilledButton(
                onPressed: () async {
                  if (await decideRequest(context, req, true)) onChanged();
                },
                child: Text(isPay ? 'Подтвердить' : 'Принять'),
              ),
            ]),
        ]),
      ),
    );
  }
}

class RequestsTab extends StatefulWidget {
  const RequestsTab({super.key});
  @override
  State<RequestsTab> createState() => _RequestsTabState();
}

class _RequestsTabState extends State<RequestsTab> {
  late Future<dynamic> _f = _load();

  Future<dynamic> _load() async {
    final res = await Future.wait([Api.i.get('/api/dashboard'), Api.i.get('/api/requests?status=pending')]);
    return {'dash': res[0], 'requests': res[1]};
  }

  Future<void> _refresh() async {
    setState(() => _f = _load());
    await _f;
  }

  @override
  Widget build(BuildContext context) {
    return Loader(
      future: _f,
      onRefresh: _refresh,
      builder: (data) {
        final dash = data['dash'] as Map;
        final reqs = data['requests'] as List;
        return ListView(padding: const EdgeInsets.only(bottom: 24), children: [
          Section('Итоги', [
            for (final cur in ['USD', 'UZS'])
              ListTile(
                dense: true,
                title: Text('Долг клиентов, $cur'),
                trailing: Text(money(dash['debt'][cur], cur), style: const TextStyle(fontSize: 16)),
              ),
            for (final cur in ['USD', 'UZS'])
              if (dash['prepaid'][cur] != '0.00')
                ListTile(dense: true, title: Text('Переплаты, $cur'), trailing: Text(money(dash['prepaid'][cur], cur))),
            if ((dash['pending_transfers'] ?? 0) > 0)
              ListTile(dense: true, title: Text('Передач ждут подтверждения клиента: ${dash['pending_transfers']}')),
            if (dash['rate'] != null)
              ListTile(dense: true, title: Text('Курс ЦБ: 1 USD = ${money(dash['rate']['usd_uzs'], 'UZS')}')),
          ]),
          if (reqs.isEmpty) const Padding(
            padding: EdgeInsets.all(24),
            child: Text('Новых заявок на оплату и возврат нет', textAlign: TextAlign.center),
          ),
          for (final r in reqs) RequestCard(r, onChanged: _refresh),
        ]);
      },
    );
  }
}
