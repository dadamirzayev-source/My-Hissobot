import 'dec.dart';
import 'l10n.dart';

String _group(String digits) {
  final b = StringBuffer();
  for (var i = 0; i < digits.length; i++) {
    if (i > 0 && (digits.length - i) % 3 == 0) b.write(' ');
    b.write(digits[i]);
  }
  return b.toString();
}

/// "1234567.50","UZS" → "1 234 567,50 сум"; "12.5","USD" → "$12,50"
String money(Object? amount, String currency) {
  final d = Dec.parse(amount?.toString()).round(2);
  final s = d.toApi();
  final neg = s.startsWith('-');
  final parts = (neg ? s.substring(1) : s).split('.');
  final frac = parts.length > 1 ? parts[1] : '00';
  final whole = _group(parts[0]);
  final body = (currency == 'UZS' && frac == '00') ? whole : '$whole,$frac';
  final sign = neg ? '−' : '';
  return currency == 'USD' ? '$sign\$$body' : tr('$sign$body сум', '$sign$body so‘m');
}

/// "3.000" → "3"; "2.500" → "2,5"
String qty(Object? q) {
  var s = Dec.parse(q?.toString()).toApi();
  if (s.contains('.')) {
    s = s.replaceAll(RegExp(r'0+$'), '');
    if (s.endsWith('.')) s = s.substring(0, s.length - 1);
  }
  return s.replaceAll('.', ',');
}

/// Баланс: плюс — клиент должен вам, минус — вы должны клиенту
String balanceText(Object? amount, String currency) {
  final d = Dec.parse(amount?.toString());
  if (d.isPositive) return tr('долг ${money(amount, currency)}', 'qarz ${money(amount, currency)}');
  if (d.isNegative) return tr('вы должны ${money((Dec.zero - d).toApi(), currency)}', 'siz qarzsiz ${money((Dec.zero - d).toApi(), currency)}');
  return '0';
}

String dateTime(String? iso) {
  if (iso == null) return '';
  final d = DateTime.tryParse(iso)?.toLocal();
  if (d == null) return '';
  String two(int v) => v.toString().padLeft(2, '0');
  return '${two(d.day)}.${two(d.month)}.${d.year} ${two(d.hour)}:${two(d.minute)}';
}

Map<String, String> get statusText => {
  'pending': tr('ждёт решения', 'qaror kutilmoqda'),
  'confirmed': tr('подтверждена', 'tasdiqlangan'),
  'approved': tr('подтверждена', 'tasdiqlangan'),
  'rejected': tr('отклонена', 'rad etilgan'),
  'cancelled': tr('отменена', 'bekor qilingan'),
};
