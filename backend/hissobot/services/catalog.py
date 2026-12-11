"""Каталог: категории и товары с фото и ценами."""

import os
import secrets

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from hissobot.config import settings
from hissobot.errors import DomainError, NotFound
from hissobot.models import Category, Product
from hissobot.money import check_currency, money

PHOTO_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAX_PHOTO = 8 * 1024 * 1024


def list_categories(db: Session) -> list[Category]:
    return list(db.scalars(select(Category).order_by(Category.name)).all())


def save_category(db: Session, name: str, category_id: int | None = None) -> Category:
    name = (name or "").strip()
    if not name:
        raise DomainError("Укажите название категории")
    if category_id:
        cat = db.get(Category, category_id)
        if cat is None:
            raise NotFound("Категория не найдена")
        cat.name = name
    else:
        cat = Category(name=name)
        db.add(cat)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DomainError("Такая категория уже есть") from None
    return cat


def delete_category(db: Session, category_id: int) -> None:
    cat = db.get(Category, category_id)
    if cat is None:
        raise NotFound("Категория не найдена")
    if db.scalars(select(Product).where(Product.category_id == category_id)).first():
        raise DomainError("В категории есть товары. Сначала перенесите их")
    db.delete(cat)
    db.commit()


def list_products(db: Session, q: str | None = None, category_id: int | None = None,
                  include_inactive: bool = False) -> list[Product]:
    stmt = select(Product).options(selectinload(Product.category)).order_by(Product.name)
    if not include_inactive:
        stmt = stmt.where(Product.is_active.is_(True))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Product.name.ilike(like), Product.sku.ilike(like)))
    return list(db.scalars(stmt).all())


def get_product(db: Session, product_id: int) -> Product:
    p = db.get(Product, product_id)
    if p is None:
        raise NotFound("Товар не найден")
    return p


def save_product(db: Session, data: dict, product_id: int | None = None) -> Product:
    """Создать или изменить товар. Остаток здесь не меняется — только через журнал склада."""
    p = get_product(db, product_id) if product_id else Product()
    if "name" in data and data["name"] is not None or not product_id:
        name = (data.get("name") or "").strip()
        if not name:
            raise DomainError("Укажите название товара")
        p.name = name
    if "category_id" in data:
        cid = data["category_id"]
        if cid and db.get(Category, cid) is None:
            raise NotFound("Категория не найдена")
        p.category_id = cid or None
    if data.get("price") is not None or not product_id:
        price = money(data.get("price", 0), "Цена")
        if price < 0:
            raise DomainError("Цена не может быть отрицательной")
        p.price = price
    if data.get("currency") is not None or not product_id:
        p.currency = check_currency(data.get("currency") or "USD")
    if "cost_price" in data:
        p.cost_price = money(data["cost_price"], "Закупочная цена") if data["cost_price"] not in (None, "") else None
    for f in ("sku", "unit", "description"):
        if f in data and data[f] is not None:
            setattr(p, f, data[f].strip() or (None if f != "unit" else "шт"))
    if not product_id:
        p.unit = p.unit or "шт"
        p.stock_qty = 0
    if data.get("is_active") is not None:
        p.is_active = bool(data["is_active"])
    if not product_id:
        db.add(p)
    db.commit()
    return p


def save_photo(db: Session, product_id: int, content: bytes, content_type: str) -> Product:
    p = get_product(db, product_id)
    ext = PHOTO_TYPES.get(content_type)
    if ext is None:
        raise DomainError("Фото должно быть в формате JPG, PNG или WEBP")
    if len(content) > MAX_PHOTO:
        raise DomainError("Фото слишком большое (больше 8 МБ)")
    os.makedirs(settings.media_dir, exist_ok=True)
    name = f"p{p.id}_{secrets.token_hex(6)}{ext}"
    with open(os.path.join(settings.media_dir, name), "wb") as f:
        f.write(content)
    old = p.photo
    p.photo = name
    db.commit()
    if old:
        try:
            os.remove(os.path.join(settings.media_dir, old))
        except OSError:
            pass
    return p
