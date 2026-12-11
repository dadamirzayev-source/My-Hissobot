/// Точные десятичные числа для денег и количества (без double).
class Dec implements Comparable<Dec> {
  final BigInt units; // значение × 10^scale
  final int scale;
  const Dec._(this.units, this.scale);

  static final zero = Dec._(BigInt.zero, 0);

  /// "1 234,5" / "12.50" / "-3" → Dec. null, если строка не число.
  static Dec? tryParse(String? raw) {
    if (raw == null) return null;
    var s = raw.replaceAll(' ', '').replaceAll(' ', '').replaceAll(',', '.').trim();
    if (s.isEmpty) return null;
    final m = RegExp(r'^([+-]?)(\d*)(?:\.(\d*))?$').firstMatch(s);
    if (m == null || ((m.group(2) ?? '').isEmpty && (m.group(3) ?? '').isEmpty)) return null;
    final frac = m.group(3) ?? '';
    final digits = '${m.group(2)}$frac';
    var v = BigInt.parse(digits.isEmpty ? '0' : digits);
    if (m.group(1) == '-') v = -v;
    return Dec._(v, frac.length);
  }

  static Dec parse(String? raw) => tryParse(raw) ?? zero;

  Dec _rescale(int s) => s == scale ? this : Dec._(units * BigInt.from(10).pow(s - scale), s);

  Dec operator +(Dec o) {
    final s = scale > o.scale ? scale : o.scale;
    return Dec._(_rescale(s).units + o._rescale(s).units, s);
  }

  Dec operator -(Dec o) => this + Dec._(-o.units, o.scale);
  Dec operator *(Dec o) => Dec._(units * o.units, scale + o.scale);

  /// Округление «половина вверх» (от нуля), как на сервере.
  Dec round(int s) {
    if (s >= scale) return _rescale(s);
    final div = BigInt.from(10).pow(scale - s);
    final neg = units.isNegative;
    final a = units.abs();
    var q = a ~/ div;
    if ((a % div) * BigInt.two >= div) q += BigInt.one;
    return Dec._(neg ? -q : q, s);
  }

  /// Деление с округлением до s знаков («половина вверх»). Для пересчёта по курсу.
  Dec div(Dec o, int s) {
    if (o.isZero) return zero;
    // (this / o) * 10^s = units*10^(o.scale + s) / (o.units*10^scale)
    final num = units * BigInt.from(10).pow(o.scale + s + 1);
    final den = o.units * BigInt.from(10).pow(scale);
    final q = Dec._(num ~/ den, s + 1); // один лишний знак для округления
    return q.round(s);
  }

  bool get isNegative => units.isNegative;
  bool get isZero => units == BigInt.zero;
  bool get isPositive => units > BigInt.zero;

  @override
  int compareTo(Dec other) {
    final s = scale > other.scale ? scale : other.scale;
    return _rescale(s).units.compareTo(other._rescale(s).units);
  }

  bool operator >(Dec o) => compareTo(o) > 0;
  bool operator <(Dec o) => compareTo(o) < 0;

  /// Строка для API: "12.50"
  String toApi() {
    if (scale == 0) return units.toString();
    final a = units.abs().toString().padLeft(scale + 1, '0');
    final r = '${a.substring(0, a.length - scale)}.${a.substring(a.length - scale)}';
    return units.isNegative ? '-$r' : r;
  }

  @override
  String toString() => toApi();

  @override
  bool operator ==(Object other) => other is Dec && compareTo(other) == 0;

  @override
  int get hashCode => toApi().hashCode;
}
