"""Инвестиции владельца в проекты. Только деньги, склад не трогается.

По каждому проекту: вложено (in), вернулось вложенное (return), прибыль (profit).
«Осталось вернуть» = вложено − вернулось. Суммы по валютам и итог в долларах по курсу ЦБ."""

from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from hissobot.errors import DomainError, NotFound
from hissobot.models import Investment, InvestmentEntry
from hissobot.money import check_currency
from hissobot.services import rates
from hissobot.services.common import clean_comment

KINDS = ("in", "return", "profit")
STATUSES = ("active", "done", "loss")
ZERO = Decimal("0")


def _dec(v, what: str) -> Decimal:
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        raise DomainError(f"Неверное число: {what}") from None


def _date(v) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        raise DomainError("Неверная дата") from None


def get(db: Session, iid: int) -> Investment:
    inv = db.get(Investment, iid)
    if inv is None:
        raise NotFound("Проект не найден")
    return inv


def save(db: Session, iid: int | None, data: dict) -> Investment:
    inv = get(db, iid) if iid else Investment(status="active")
    if "name" in data or not iid:
        name = (data.get("name") or "").strip()
        if not name:
            raise DomainError("Укажите название проекта")
        inv.name = name[:200]
    if "partner" in data:
        inv.partner = (data.get("partner") or "").strip()[:200] or None
    if "share_pct" in data:
        s = data.get("share_pct")
        if s in (None, ""):
            inv.share_pct = None
        else:
            s = _dec(s, "доля")
            if not ZERO < s <= 100:
                raise DomainError("Доля — от 0 до 100 %")
            inv.share_pct = s
    if "started_on" in data:
        inv.started_on = _date(data.get("started_on"))
    if "note" in data:
        inv.note = clean_comment(data.get("note"))
    if data.get("status") is not None:
        if data["status"] not in STATUSES:
            raise DomainError("Статус: активный, завершён или убыток")
        inv.status = data["status"]
    if not iid:
        db.add(inv)
    db.commit()
    return inv


def add_entry(db: Session, iid: int, kind: str, amount, currency: str, on_date=None, comment: str | None = None) -> InvestmentEntry:
    inv = get(db, iid)
    if kind not in KINDS:
        raise DomainError("Неизвестный вид записи")
    a = _dec(amount, "сумма")
    if a <= 0:
        raise DomainError("Сумма должна быть больше нуля")
    e = InvestmentEntry(investment_id=inv.id, kind=kind, amount=a.quantize(Decimal("0.01")), currency=check_currency(currency),
                        on_date=_date(on_date) or date.today(), comment=clean_comment(comment))
    db.add(e)
    db.commit()
    return e


def delete_entry(db: Session, iid: int, eid: int) -> None:
    e = db.get(InvestmentEntry, eid)
    if e is None or e.investment_id != iid:
        raise NotFound("Запись не найдена")
    db.delete(e)
    db.commit()


def _usd(m: dict, usd_uzs: Decimal | None) -> Decimal | None:
    if not usd_uzs:
        return m["USD"] if m["UZS"] == 0 else None
    return (m["USD"] + m["UZS"] / usd_uzs).quantize(Decimal("0.01"))


def totals(entries, usd_uzs: Decimal | None) -> dict:
    sums = {k: {"USD": ZERO, "UZS": ZERO} for k in KINDS}
    for e in entries:
        sums[e.kind][e.currency] += Decimal(e.amount)
    left = {c: sums["in"][c] - sums["return"][c] for c in ("USD", "UZS")}
    return {"invested": sums["in"], "returned": sums["return"], "profit": sums["profit"], "left": left,
            "invested_usd": _usd(sums["in"], usd_uzs), "returned_usd": _usd(sums["return"], usd_uzs),
            "profit_usd": _usd(sums["profit"], usd_uzs), "left_usd": _usd(left, usd_uzs)}


def rate(db: Session) -> Decimal | None:
    r = rates.latest(db)
    return Decimal(r.usd_uzs) if r and r.usd_uzs else None


def list_all(db: Session) -> list[Investment]:
    return list(db.scalars(select(Investment).order_by(Investment.status != "active", Investment.id.desc())).all())


def overview(db: Session) -> dict:
    """Итоги по всем проектам: вложено, вернулось, прибыль; «осталось» — только по активным."""
    usd_uzs = rate(db)
    items = list_all(db)
    all_entries = [e for i in items for e in i.entries]
    t = totals(all_entries, usd_uzs)
    active = [i for i in items if i.status == "active"]
    t_active = totals([e for i in active for e in i.entries], usd_uzs)
    t["left"], t["left_usd"] = t_active["left"], t_active["left_usd"]
    t["active_count"] = len(active)
    return {"totals": t, "projects": [(i, totals(i.entries, usd_uzs)) for i in items], "rate": usd_uzs}
