import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';

import '../api.dart';
import '../theme.dart';
import '../format.dart';
import '../widgets.dart';
import 'clients.dart';
import 'requests.dart';
import 'transfer.dart';

/// Карточка клиента: баланс, товары на руках, ожидающие заявки, история с комментариями.
class ClientCard extends StatefulWidget {
  final int id;
  const ClientCard(this.id, {super.key});
  @override
  State<ClientCard> createState() => _ClientCardState();
}

class _ClientCardState extends State<ClientCard> {
  late Future<dynamic> _f = _load();
  Map? _client;

  Future<dynamic> _load() async {
    final d = await Api.i.get('/api/clients/${widget.id}');
    _client = d['client'];
    return d;
  }

  Future<void> _refresh() async {
    setState(() => _f = _load());
    await _f;
  }

  Future<void> _invite() async {
    final r = await guard(context, () => Api.i.post('/api/clients/${widget.id}/invite'));
    if (r == null || !mounted) return;
    final link = r['link'] ?? 'start=inv_${r['token']}';
    void copy(BuildContext ctx) {
      Clipboard.setData(ClipboardData(text: link));
      Navigator.pop(ctx);
      showOk(context, 'Ссылка скопирована');
    }

    await showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Приглашение в Telegram'),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const Text('Отправьте эту ссылку клиенту. Она одноразовая и действует 7 дней.'),
          const SizedBox(height: 12),
          // ссылка в рамке; нажатие по ней тоже копирует
          InkWell(
            borderRadius: BorderRadius.circular(14),
            onTap: () => copy(ctx),
            child: Container(
              padding: const EdgeInsets.fromLTRB(14, 10, 6, 10),
              decoration: BoxDecoration(
                color: const Color(0x990B1834),
                borderRadius: BorderRadius.circular(14),
                border: Border.all(color: AppColors.cardBorder),
              ),
              child: Row(children: [
                Expanded(child: Text(link, style: const TextStyle(fontWeight: FontWeight.w600))),
                const Icon(Icons.copy_rounded, color: AppColors.accentLight),
              ]),
            ),
          ),
          const SizedBox(height: 16),
          FilledButton.icon(
            onPressed: () => copy(ctx),
            icon: const Icon(Icons.copy_rounded),
            label: const Padding(padding: EdgeInsets.all(10), child: Text('Копировать ссылку')),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: () {
              Navigator.pop(ctx);
              SharePlus.instance.share(ShareParams(text: 'Подключитесь к учёту MY HISSOBOT: $link'));
            },
            icon: const Icon(Icons.send_rounded),
            label: const Padding(padding: EdgeInsets.all(10), child: Text('Отправить в Telegram')),
          ),
        ]),
        actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Закрыть'))],
      ),
    );
  }

  Future<void> _recordPayment({bool payout = false}) async {
    final amount = TextEditingController();
    final comment = TextEditingController();
    var cur = 'USD';
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, set) => AlertDialog(
          title: Text(payout ? 'Отдал деньги клиенту' : 'Получил деньги'),
          content: Column(mainAxisSize: MainAxisSize.min, children: [
            SegmentedButton<String>(
              segments: const [ButtonSegment(value: 'USD', label: Text('USD')), ButtonSegment(value: 'UZS', label: Text('UZS'))],
              selected: {cur},
              onSelectionChanged: (s) => set(() => cur = s.first),
            ),
            NumberField(amount, 'Сумма'),
            if (payout)
              const Padding(
                padding: EdgeInsets.only(top: 8),
                child: Text('Клиент подтвердит получение в боте. Баланс изменится после подтверждения.',
                    style: TextStyle(color: AppColors.muted, fontSize: 13)),
              ),
            TextField(controller: comment, decoration: const InputDecoration(labelText: 'Комментарий')),
          ]),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Отмена')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Записать')),
          ],
        ),
      ),
    );
    if (ok != true || !mounted) return;
    final r = await guard(context, () => Api.i.post('/api/clients/${widget.id}/${payout ? 'payouts' : 'payments'}',
        {'amount': numOrNull(amount) ?? '', 'currency': cur, 'comment': comment.text}));
    if (r != null && mounted) {
      showOk(context, payout ? 'Отправлено клиенту на подтверждение' : 'Оплата записана. Клиент получит уведомление');
      _refresh();
    }
  }

  Future<void> _menu(String v) async {
    if (v == 'edit' && _client != null) {
      if (await editClient(context, _client) != null) _refresh();
    } else if (v == 'unlink') {
      final c = await askComment(context, 'Отвязать Telegram клиента?', 'Отвязать', hint: 'Причина (необязательно)');
      if (c == null || !mounted) return;
      if (await guard(context, () => Api.i.post('/api/clients/${widget.id}/unlink')) != null) _refresh();
    } else if (v == 'archive' && _client != null) {
      if (await guard(context, () => Api.i.patch('/api/clients/${widget.id}', {'archived': !(_client!['archived'] as bool)})) != null) {
        _refresh();
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return GlowScaffold(
      appBar: AppBar(
        title: Text(_client?['name'] ?? 'Клиент'),
        actions: [
          PopupMenuButton<String>(
            onSelected: _menu,
            itemBuilder: (_) => [
              const PopupMenuItem(value: 'edit', child: Text('Изменить')),
              if (_client?['telegram_linked'] == true) const PopupMenuItem(value: 'unlink', child: Text('Отвязать Telegram')),
              PopupMenuItem(value: 'archive', child: Text(_client?['archived'] == true ? 'Вернуть из архива' : 'В архив')),
            ],
          ),
        ],
      ),
      body: Loader(
        future: _f,
        onRefresh: _refresh,
        builder: (d) {
          final c = d['client'] as Map;
          final bal = d['balance'] as Map;
          final pend = d['pending'] as Map;
          final holdings = d['holdings'] as List;
          final history = d['history'] as List;
          return ListView(padding: const EdgeInsets.only(bottom: 32), children: [
            Section('Баланс', icon: Icons.account_balance_wallet_outlined, [
              for (final cur in ['USD', 'UZS'])
                ListTile(
                  dense: true,
                  title: Text(cur),
                  trailing: Text(balanceText(bal[cur], cur), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
                ),
              if ((c['phone'] ?? '').toString().isNotEmpty) ListTile(dense: true, leading: const Icon(Icons.phone), title: Text(c['phone'])),
              ListTile(
                dense: true,
                leading: Icon(c['telegram_linked'] ? Icons.check_circle : Icons.link_off,
                    color: c['telegram_linked'] ? AppColors.green : AppColors.muted),
                title: Text(c['telegram_linked']
                    ? 'Telegram подключён${c['telegram_username'] != null ? ' (@${c['telegram_username']})' : ''}'
                    : 'Telegram не подключён'),
              ),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 12),
                child: Wrap(spacing: 8, runSpacing: 8, children: [
                  if (c['telegram_linked'])
                    FilledButton.icon(
                      icon: const Icon(Icons.local_shipping_outlined),
                      label: const Text('Передать товар'),
                      onPressed: () async {
                        final done = await Navigator.push(
                            context, MaterialPageRoute(builder: (_) => TransferScreen(clientId: c['id'], clientName: c['name'])));
                        if (done == true) _refresh();
                      },
                    )
                  else
                    FilledButton.icon(icon: const Icon(Icons.send), label: const Text('Пригласить в Telegram'), onPressed: _invite),
                  OutlinedButton.icon(icon: const Icon(Icons.payments_outlined), label: const Text('Получил деньги'), onPressed: _recordPayment),
                  if (c['telegram_linked']) ...[
                    OutlinedButton.icon(
                      icon: const Icon(Icons.shopping_cart_outlined),
                      label: const Text('Купил у клиента'),
                      onPressed: () async {
                        final done = await Navigator.push(context,
                            MaterialPageRoute(builder: (_) => TransferScreen(clientId: c['id'], clientName: c['name'], purchase: true)));
                        if (done == true) _refresh();
                      },
                    ),
                    OutlinedButton.icon(
                      icon: const Icon(Icons.outbox_outlined),
                      label: const Text('Отдал деньги'),
                      onPressed: () => _recordPayment(payout: true),
                    ),
                  ],
                ]),
              ),
            ]),
            if ((pend['transfers'] as List).isNotEmpty || ((pend['payouts'] ?? []) as List).isNotEmpty)
              Section('Ждут подтверждения клиента', icon: Icons.hourglass_top, iconColor: AppColors.orange, [
                for (final p in (pend['payouts'] ?? []) as List)
                  ListTile(
                    title: Text('Отдал деньги №${p['id']}'),
                    subtitle: Text(money(p['amount'], p['currency'])),
                    trailing: TextButton(
                      child: const Text('Отменить'),
                      onPressed: () async {
                        final cm = await askComment(context, 'Отменить запись №${p['id']}?', 'Отменить');
                        if (cm == null || !context.mounted) return;
                        if (await guard(context, () => Api.i.post('/api/payouts/${p['id']}/cancel', {'comment': cm.comment})) != null) {
                          _refresh();
                        }
                      },
                    ),
                  ),
                for (final t in pend['transfers'])
                  ListTile(
                    title: Text('${t['direction'] == 'in' ? 'Покупка' : 'Передача'} №${t['id']}'),
                    subtitle: Text((t['items'] as List).map((i) => '${i['product']} × ${qty(i['qty'])}').join(', ')),
                    trailing: TextButton(
                      child: const Text('Отменить'),
                      onPressed: () async {
                        final cm = await askComment(context, 'Отменить №${t['id']}?', 'Отменить');
                        if (cm == null || !context.mounted) return;
                        if (await guard(context, () => Api.i.post('/api/transfers/${t['id']}/cancel', {'comment': cm.comment})) != null) {
                          _refresh();
                        }
                      },
                    ),
                  ),
              ]),
            for (final p in pend['payments']) RequestCard({...p, 'type': 'payment'}, onChanged: _refresh, showClient: false),
            for (final r in pend['returns']) RequestCard({...r, 'type': 'return'}, onChanged: _refresh, showClient: false),
            Section('Товары на руках', icon: Icons.inventory_2_outlined, iconColor: AppColors.purple, [
              if (holdings.isEmpty) const ListTile(dense: true, title: Text('Нет')),
              for (final h in holdings)
                ListTile(
                  dense: true,
                  title: Text(h['product']),
                  subtitle: Text('по ${money(h['unit_price'], h['currency'])} · передача №${h['transfer_id']}'
                      '${h['pending_return'] != '0.000' ? ' · в заявке на возврат ${qty(h['pending_return'])}' : ''}'),
                  trailing: Text('${qty(h['on_hand'])} ${h['unit']}', style: const TextStyle(fontSize: 16)),
                ),
            ]),
            Section('История', icon: Icons.history, iconColor: AppColors.green, [
              if (history.isEmpty) const ListTile(dense: true, title: Text('Пока пусто')),
              for (final e in history)
                ListTile(
                  dense: true,
                  leading: IconTile(e['actor'] == 'client' ? Icons.person_outline : Icons.storefront_outlined,
                      color: e['actor'] == 'client' ? AppColors.purple : AppColors.accentLight, size: 36),
                  title: Text(e['text']),
                  subtitle: Text([
                    dateTime(e['created_at']),
                    if ((e['comment'] ?? '').toString().isNotEmpty) '💬 ${e['comment']}',
                  ].join('\n')),
                ),
            ]),
          ]);
        },
      ),
    );
  }
}
