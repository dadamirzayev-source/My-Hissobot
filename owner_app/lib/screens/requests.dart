import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../theme.dart';
import '../format.dart';
import '../widgets.dart';
import 'deals.dart';
import 'investments.dart';
import '../l10n.dart';

/// Подтверждение или отклонение заявки на оплату/возврат с комментарием.
Future<bool> decideRequest(BuildContext context, Map req, bool approve) async {
  final isPay = req['type'] == 'payment';
  final title = approve
      ? (isPay ? tr('Подтвердить оплату №${req['id']}?', 'To‘lov №${req['id']} ni tasdiqlaysizmi?') : tr('Принять возврат №${req['id']}?', 'Qaytarish №${req['id']} ni qabul qilasizmi?'))
      : (isPay ? tr('Отклонить оплату №${req['id']}?', 'To‘lov №${req['id']} ni rad etasizmi?') : tr('Отклонить возврат №${req['id']}?', 'Qaytarish №${req['id']} ni rad etasizmi?'));
  final c = await askComment(context, title, approve ? tr('Подтвердить', 'Tasdiqlash') : tr('Отклонить', 'Rad etish'));
  if (c == null || !context.mounted) return false;
  final path = isPay ? '/api/payments/${req['id']}/decision' : '/api/returns/${req['id']}/decision';
  final r = await guard(context, () => Api.i.post(path, {'approve': approve, 'comment': c.comment}));
  if (r == null || !context.mounted) return false;
  showOk(context, r['changed'] == true ? tr('Готово', 'Tayyor') : (r['message'] ?? tr('Заявка уже обработана', 'Ariza allaqachon ko‘rib chiqilgan')));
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
            IconTile(isPay ? Icons.payments_rounded : Icons.undo_rounded,
                color: isPay ? AppColors.green : AppColors.orange, size: 38),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                tr('${isPay ? 'Оплата' : 'Возврат'} №${req['id']}${showClient ? ' · ${req['client']}' : ''}', '${isPay ? 'To‘lov' : 'Qaytarish'} №${req['id']}${showClient ? ' · ${req['client']}' : ''}'),
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
            ),
            Text(dateTime(req['created_at']), style: TextStyle(color: AppColors.muted, fontSize: 12)),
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
              child: Text(tr('Клиент: «${req['client_comment']}»', 'Mijoz: «${req['client_comment']}»'), style: const TextStyle(fontStyle: FontStyle.italic)),
            ),
          if ((req['owner_comment'] ?? '').toString().isNotEmpty)
            Text(tr('Вы: «${req['owner_comment']}»', 'Siz: «${req['owner_comment']}»'), style: const TextStyle(fontStyle: FontStyle.italic)),
          if (!pending) Text(statusText[req['status']] ?? req['status'], style: TextStyle(color: AppColors.muted)),
          if (pending)
            Row(mainAxisAlignment: MainAxisAlignment.end, children: [
              TextButton(
                onPressed: () async {
                  if (await decideRequest(context, req, false)) onChanged();
                },
                child: Text(tr('Отклонить', 'Rad etish')),
              ),
              const SizedBox(width: 8),
              FilledButton(
                onPressed: () async {
                  if (await decideRequest(context, req, true)) onChanged();
                },
                child: Text(isPay ? tr('Подтвердить', 'Tasdiqlash') : tr('Принять', 'Qabul qilish')),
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

Widget _row(IconData icon, Color color, String title, String? value, {VoidCallback? onTap}) => InkWell(
      onTap: onTap,
      child: Container(
      decoration: const BoxDecoration(border: Border(top: BorderSide(color: AppColors.divider))),
      margin: const EdgeInsets.symmetric(horizontal: 16),
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Row(children: [
        IconTile(icon, color: color),
        const SizedBox(width: 14),
        Expanded(child: Text(title, style: const TextStyle(fontSize: 16, color: AppColors.text))),
        if (value != null) Text(value, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800, color: AppColors.text)),
        if (onTap != null) const Icon(Icons.chevron_right_rounded, color: AppColors.muted),
      ]),
    ),
    );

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

  /// Суммы в каждой валюте отдельно, без пересчёта: «$926,00\n400 000 сум».
  String _both(Map both) =>
      ['USD', 'UZS'].where((k) => both[k] != '0.00').map((k) => money(both[k], k)).join('\n').ifEmpty(r'$0,00');

  Future<void> _open(Widget screen) async {
    await Navigator.push(context, MaterialPageRoute(builder: (_) => screen));
    _refresh();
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
          Section(tr('Итоги', 'Natijalar'), icon: Icons.bar_chart_rounded, [
            _row(Icons.people_alt_rounded, AppColors.accentLight, tr('Клиенты должны вам', 'Mijozlar sizga qarz'),
                _both(dash['debt']), onTap: () => _open(const DebtScreen())),
            if (dash['prepaid']['USD'] != '0.00' || dash['prepaid']['UZS'] != '0.00')
              _row(Icons.account_balance_wallet_rounded, AppColors.purple, tr('Вы должны клиентам', 'Siz mijozlarga qarzsiz'),
                  _both(dash['prepaid']), onTap: () => _open(const DebtScreen(owes: true))),
            _row(
                Icons.rocket_launch_outlined,
                AppColors.orange,
                tr('В проектах · ${dash['investments']?['active'] ?? 0}', 'Loyihalarda · ${dash['investments']?['active'] ?? 0}'),
                dash['investments']?['left_usd'] != null ? money(dash['investments']['left_usd'], 'USD') : null,
                onTap: () => _open(const InvestmentsScreen())),
            _row(Icons.hourglass_top_rounded, AppColors.orange,
                tr('Ждут подтверждения\nвас: ${dash['wait_owner'] ?? 0} · клиента: ${dash['wait_client'] ?? 0}', 'Tasdiq kutilmoqda\nsizning: ${dash['wait_owner'] ?? 0} · mijozning: ${dash['wait_client'] ?? 0}'), null,
                onTap: () => _open(const WaitingScreen())),
            if (dash['rate'] != null)
              _row(Icons.sync_rounded, AppColors.green, tr('Курс ЦБ: 1 USD = ${money(dash['rate']['usd_uzs'], 'UZS')}', 'MB kursi: 1 USD = ${money(dash['rate']['usd_uzs'], 'UZS')}'), null),
          ]),
          if (reqs.isEmpty) EmptyState(tr('Новых заявок на оплату\nи возврат нет', 'To‘lov va qaytarish bo‘yicha\nyangi arizalar yo‘q')),
          for (final r in reqs)
            r['type'] == 'transfer'
                ? DealCard(r, onChanged: _refresh)
                : r['type'] == 'payout'
                    ? PayoutCard(r, onChanged: _refresh)
                    : RequestCard(r, onChanged: _refresh),
        ]);
      },
    );
  }
}

extension on String {
  String ifEmpty(String other) => isEmpty ? other : this;
}
