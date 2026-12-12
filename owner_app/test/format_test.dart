import 'package:flutter_test/flutter_test.dart';
import 'package:owner_app/dec.dart';
import 'package:owner_app/format.dart';
import 'package:owner_app/widgets.dart';

void main() {
  test(r'валюта по сумме: меньше 10 000 — $, от 10 000 — SUM', () {
    expect(guessCurrency('150'), 'USD');
    expect(guessCurrency('9 999,99'), 'USD');
    expect(guessCurrency('10000'), 'UZS');
    expect(guessCurrency('1 250 000'), 'UZS');
    expect(guessCurrency(''), null);
  });

  test('деление по курсу', () {
    expect(Dec.parse('1214771').div(Dec.parse('12147.71'), 2).toApi(), '100.00');
    expect(Dec.parse('100').div(Dec.parse('3'), 2).toApi(), '33.33');
    expect(Dec.parse('200').div(Dec.parse('3'), 2).toApi(), '66.67');
  });

  test('деньги без float', () {
    expect((Dec.parse('0.1') * Dec.parse('3')).round(2).toApi(), '0.30');
    expect((Dec.parse('2,5') * Dec.parse('10.005')).round(2).toApi(), '25.01');
    expect(Dec.tryParse('abc'), isNull);
    expect(Dec.parse('1 250 000').toApi(), '1250000');
  });

  test('форматирование', () {
    expect(money('1234567.50', 'UZS'), '1 234 567,50 сум');
    expect(money('1500000.00', 'UZS'), '1 500 000 сум');
    expect(money('12.5', 'USD'), '\$12,50');
    expect(money('-30.00', 'USD'), '−\$30,00');
    expect(qty('3.000'), '3');
    expect(qty('2.500'), '2,5');
    expect(balanceText('-5.00', 'USD'), 'вы должны \$5,00');
  });
}
