import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';

import '../api.dart';
import '../theme.dart';
import '../dec.dart';
import '../format.dart';
import '../widgets.dart';
import 'clients.dart';
import 'correct.dart';
import 'deals.dart';
import 'requests.dart';
import 'transfer.dart';
import '../l10n.dart';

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
    if (mounted) setState(() => _client = d['client']);  // имя клиента в заголовке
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
      showOk(context, tr('Ссылка скопирована', 'Havola nusxalandi'));
    }

    await showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(tr('Приглашение в Telegram', 'Telegramga taklif')),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(tr('Отправьте эту ссылку клиенту. Она одноразовая и действует 7 дней.', 'Bu havolani mijozga yuboring. U bir martalik va 7 kun amal qiladi.')),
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
            label: Padding(padding: EdgeInsets.all(10), child: Text(tr('Копировать ссылку', 'Havolani nusxalash'))),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: () {
              Navigator.pop(ctx);
              SharePlus.instance.share(ShareParams(text: tr('Nano Energy — подключитесь к учёту: $link', 'Nano Energy — hisobga ulaning: $link')));
            },
            icon: const Icon(Icons.send_rounded),
            label: Padding(padding: EdgeInsets.all(10), child: Text(tr('Отправить в Telegram', 'Telegramda yuborish'))),
          ),
        ]),
        actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: Text(tr('Закрыть', 'Yopish')))],
      ),
    );
  }

  Future<void> _recordPayment({bool payout = false}) async {
    final amount = TextEditingController();
    final comment = TextEditingController();
    var cur = 'USD';
    var manual = false; // валюту выбрали сами — по сумме больше не переключаем
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, set) => AlertDialog(
          title: Text(payout ? tr('Отдал деньги клиенту', 'Mijozga pul berdim') : tr('Получил деньги', 'Pul oldim')),
          content: Column(mainAxisSize: MainAxisSize.min, children: [
            currencyPicker(cur, (v) => set(() {
                  cur = v;
                  manual = true;
                })),
            NumberField(amount, tr('Сумма', 'Summa'), suffix: curLabel[cur], onChanged: (t) {
              final g = guessCurrency(t);
              if (!manual && g != null && g != cur) set(() => cur = g);
            }),
            if (payout)
              Padding(
                padding: EdgeInsets.only(top: 8),
                child: Text(tr('Записывается сразу. Клиент получит уведомление с остатком.', 'Darhol yoziladi. Mijozga qoldiq bilan xabar boradi.'),
                    style: TextStyle(color: AppColors.muted, fontSize: 13)),
              ),
            TextField(controller: comment, decoration: InputDecoration(labelText: tr('Комментарий', 'Izoh'))),
          ]),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(tr('Отмена', 'Bekor'))),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(tr('Записать', 'Yozish'))),
          ],
        ),
      ),
    );
    if (ok != true || !mounted) return;
    if (!await checkBigUsd(context, {cur: Dec.parse(amount.text)}) || !mounted) return;
    final r = await guard(context, () => Api.i.post('/api/clients/${widget.id}/${payout ? 'payouts' : 'payments'}',
        {'amount': numOrNull(amount) ?? '', 'currency': cur, 'comment': comment.text}));
    if (r != null && mounted) {
      showOk(context, payout ? tr('Записано. Клиент получил уведомление', 'Yozildi. Mijozga xabar bordi') : tr('Оплата записана. Клиент получил уведомление', 'To‘lov yozildi. Mijozga xabar bordi'));
      _refresh();
    }
  }

  Future<void> _menu(String v) async {
    if (v == 'edit' && _client != null) {
      if (await editClient(context, _client) != null) _refresh();
    } else if (v == 'unlink') {
      final c = await askComment(context, tr('Отвязать Telegram клиента?', 'Mijozning Telegramini uzasizmi?'), tr('Отвязать', 'Uzish'), hint: tr('Причина (необязательно)', 'Sabab (ixtiyoriy)'));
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
        title: Text(_client?['name'] ?? tr('Клиент', 'Mijoz')),
        actions: [
          PopupMenuButton<String>(
            onSelected: _menu,
            itemBuilder: (_) => [
              PopupMenuItem(value: 'edit', child: Text(tr('Изменить', 'O‘zgartirish'))),
              if (_client?['telegram_linked'] == true) PopupMenuItem(value: 'unlink', child: Text(tr('Отвязать Telegram', 'Telegramni uzish'))),
              PopupMenuItem(value: 'archive', child: Text(_client?['archived'] == true ? tr('Вернуть из архива', 'Arxivdan qaytarish') : tr('В архив', 'Arxivga'))),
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
          final history = d['history'] as List;
          return ListView(padding: const EdgeInsets.only(bottom: 32), children: [
            Section(tr('Баланс', 'Balans'), icon: Icons.account_balance_wallet_outlined, [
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
                    ? tr('Telegram подключён${c['telegram_username'] != null ? ' (@${c['telegram_username']})' : ''}', 'Telegram ulangan${c['telegram_username'] != null ? ' (@${c['telegram_username']})' : ''}')
                    : tr('Telegram не подключён', 'Telegram ulanmagan')),
              ),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 12),
                child: Wrap(spacing: 8, runSpacing: 8, children: [
                  if (c['telegram_linked'])
                    FilledButton.icon(
                      icon: const Icon(Icons.local_shipping_outlined),
                      label: Text(tr('Передать товар', 'Tovar berish')),
                      onPressed: () async {
                        final done = await Navigator.push(
                            context, MaterialPageRoute(builder: (_) => TransferScreen(clientId: c['id'], clientName: c['name'])));
                        if (done == true) _refresh();
                      },
                    )
                  else
                    FilledButton.icon(icon: const Icon(Icons.send), label: Text(tr('Пригласить в Telegram', 'Telegramga taklif qilish')), onPressed: _invite),
                  OutlinedButton.icon(icon: const Icon(Icons.payments_outlined), label: Text(tr('Получил деньги', 'Pul oldim')), onPressed: _recordPayment),
                  if (c['telegram_linked']) ...[
                    OutlinedButton.icon(
                      icon: const Icon(Icons.shopping_cart_outlined),
                      label: Text(tr('Купил у клиента', 'Mijozdan sotib oldim')),
                      onPressed: () async {
                        final done = await Navigator.push(context,
                            MaterialPageRoute(builder: (_) => TransferScreen(clientId: c['id'], clientName: c['name'], purchase: true)));
                        if (done == true) _refresh();
                      },
                    ),
                    OutlinedButton.icon(
                      icon: const Icon(Icons.outbox_outlined),
                      label: Text(tr('Отдал деньги', 'Pul berdim')),
                      onPressed: () => _recordPayment(payout: true),
                    ),
                  ],
                ]),
              ),
            ]),
            for (final p in (pend['payouts'] ?? []) as List) PayoutCard(p, onChanged: _refresh, showClient: false),
            for (final t in pend['transfers']) DealCard(t, onChanged: _refresh, showClient: false),
            for (final p in pend['payments']) RequestCard({...p, 'type': 'payment'}, onChanged: _refresh, showClient: false),
            for (final r in pend['returns']) RequestCard({...r, 'type': 'return'}, onChanged: _refresh, showClient: false),
            Section(tr('История', 'Tarix'), icon: Icons.history, iconColor: AppColors.green, [
              if (history.isEmpty) ListTile(dense: true, title: Text(tr('Пока пусто', 'Hozircha bo‘sh'))),
              for (final e in history)
                ListTile(
                  dense: true,
                  leading: IconTile(e['actor'] == 'client' ? Icons.person_outline : Icons.storefront_outlined,
                      color: e['actor'] == 'client' ? AppColors.purple : AppColors.accentLight, size: 36),
                  title: Text(tr(e['text'], e['text_uz'] ?? e['text'])),
                  subtitle: Text([
                    dateTime(e['created_at']),
                    if ((e['comment'] ?? '').toString().isNotEmpty) '💬 ${e['comment']}',
                  ].join('\n')),
                  trailing: fixableKinds.contains(e['kind'])
                      ? IconButton(
                          tooltip: tr('Исправить', 'Tuzatish'),
                          icon: const Icon(Icons.edit_outlined, color: AppColors.muted, size: 20),
                          onPressed: () async {
                            if (await correctRecord(context, e['ref_type'], e['ref_id'])) _refresh();
                          },
                        )
                      : null,
                ),
            ]),
          ]);
        },
      ),
    );
  }
}
