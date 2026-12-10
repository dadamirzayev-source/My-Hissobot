"""Деньги и количество — только Decimal, без float."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from hissobot.errors import DomainError

CENT = Decimal("0.01")
QTY_STEP = Decimal("0.001")
CURRENCIES = ("USD", "UZS")


def to_decimal(value, what: str = "Число") -> Decimal:
    if isinstance(value, float):
        value = repr(value)
    if isinstance(value, str):
        value = value.replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        d = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise DomainError(f"{what}: неверное значение") from None
    if not d.is_finite():
        raise DomainError(f"{what}: неверное значение")
    return d


def money(value, what: str = "Сумма") -> Decimal:
    return to_decimal(value, what).quantize(CENT, rounding=ROUND_HALF_UP)


def qty(value, what: str = "Количество") -> Decimal:
    d = to_decimal(value, what)
    if d != d.quantize(QTY_STEP):
        raise DomainError(f"{what}: не больше 3 знаков после запятой")
    return d.quantize(QTY_STEP)


def line_total(q: Decimal, price: Decimal) -> Decimal:
    return (q * price).quantize(CENT, rounding=ROUND_HALF_UP)


def check_currency(cur: str) -> str:
    cur = (cur or "").upper()
    if cur not in CURRENCIES:
        raise DomainError("Валюта должна быть USD или UZS")
    return cur


def fmt_money(amount: Decimal, currency: str, lang: str = "ru") -> str:
    """1234567.5 UZS -> '1 234 567,50 сум'; 12.5 USD -> '$12,50'."""
    a = Decimal(amount).quantize(CENT)
    sign = "−" if a < 0 else ""
    whole, frac = f"{abs(a):.2f}".split(".")
    whole = f"{int(whole):,}".replace(",", " ")
    body = whole if (currency == "UZS" and frac == "00") else f"{whole},{frac}"
    return f"{sign}${body}" if currency == "USD" else f"{sign}{body} {'so‘m' if lang == 'uz' else 'сум'}"


def fmt_qty(q: Decimal) -> str:
    q = Decimal(q).normalize()
    s = f"{q:f}"
    return s.replace(".", ",")
