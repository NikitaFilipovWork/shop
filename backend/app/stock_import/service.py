"""Застосування файла залишків до бази.

- Знайдений товар (за кодом Торгсофту → артикулом → штрихкодом): оновлюємо залишок і ціну.
- Новий товар: додаємо ПРИХОВАНИМ (is_published=False): що продавати на сайті, вирішує менеджер.
  Кольори однієї моделі Торгсофту (ModelGoodID) стають варіантами одного товару.
- apply=False — «Перевірити»: рахуємо зміни, але нічого не зберігаємо.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Category, Order, OrderItem, OrderStatus, Product, Variant
from app.stock_import.parser import ParsedFile, RowError, StockRow
from app.text import slugify


@dataclass
class Change:
    label: str
    sku: str | None
    stock: tuple[int, int] | None = None  # (було, стало)
    price: tuple[Decimal, Decimal] | None = None


@dataclass
class Reserved:
    """Товар у оплачених, ще не відправлених замовленнях сайту."""

    label: str
    qty: int
    orders: list[str]


@dataclass
class ImportReport:
    applied: bool
    updated: int = 0
    unchanged: int = 0
    created_products: int = 0
    created_variants: int = 0
    zeroed: int = 0
    changes: list[Change] = field(default_factory=list)
    new_products: list[str] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    reserved: list[Reserved] = field(default_factory=list)


# Підбір категорії для нового товару за першими словами назви: менеджеру лишається перевірити й опублікувати.
# Ключ — початок слова в назві товару, значення — початки назв категорій, у яких шукаємо.
CATEGORY_HINTS: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (("рюкзак", "ранец", "ранець"), ("рюкзак",)),
    (("пенал",), ("пенал",)),
    (("термокружк", "термочашк", "термос"), ("термос",)),
    (("пляшк", "бутилк", "бутылк"), ("пляшк",)),
    (("сумк", "шопер", "бананк"), ("сумк",)),
]


async def _guess_category(session: AsyncSession, name: str, cache: dict) -> int | None:
    if "categories" not in cache:
        cache["categories"] = [(c.id, c.name.casefold()) for c in await session.scalars(select(Category))]
    words = name.casefold().replace("-", " ").split()
    for word_starts, category_starts in CATEGORY_HINTS:
        if any(w.startswith(word_starts) for w in words):
            for cid, cname in cache["categories"]:
                if cname.startswith(category_starts):
                    return cid
    return None


def _key(row: StockRow) -> str:
    if row.torgsoft_id is not None:
        return f"id:{row.torgsoft_id}"
    if row.sku:
        return f"sku:{row.sku}"
    return f"bc:{row.barcode}"


def _merge_duplicates(rows: list[StockRow]) -> list[StockRow]:
    """Один товар кількома рядками (різні склади) — сумуємо залишок."""
    merged: dict[str, StockRow] = {}
    for row in rows:
        key = _key(row)
        if key in merged:
            merged[key].stock += row.stock
        else:
            merged[key] = StockRow(**vars(row))
    return list(merged.values())


async def import_stock(
    session: AsyncSession, parsed: ParsedFile, *, apply: bool, zero_missing: bool = False
) -> ImportReport:
    report = ImportReport(applied=apply, errors=list(parsed.errors))

    variants = list(await session.scalars(select(Variant).options(selectinload(Variant.product))))
    by_tid = {v.torgsoft_id: v for v in variants if v.torgsoft_id is not None}
    by_sku = {v.sku: v for v in variants if v.sku}
    by_barcode = {v.barcode: v for v in variants if v.barcode}
    models = {
        p.torgsoft_model_id: p
        for p in await session.scalars(
            select(Product).where(Product.torgsoft_model_id.is_not(None)).options(selectinload(Product.variants))
        )
    }
    slugs = set(await session.scalars(select(Product.slug)))
    new_by_name: dict[str, Product] = {}
    guesses: dict = {}
    seen: set[int] = set()

    def find(row: StockRow) -> Variant | None:
        if row.torgsoft_id is not None and row.torgsoft_id in by_tid:
            return by_tid[row.torgsoft_id]
        if row.sku and row.sku in by_sku:
            return by_sku[row.sku]
        if row.barcode and row.barcode in by_barcode:
            return by_barcode[row.barcode]
        return None

    for row in _merge_duplicates(parsed.items):
        variant = find(row)
        if variant is not None:
            seen.add(variant.id)
            _update(variant, row, report, by_tid)
            continue

        ident = row.sku or row.barcode or str(row.torgsoft_id)
        if not row.name:
            report.errors.append(RowError(row.line, f"Товар «{ident}» не знайдено, а назви у файлі немає — не можу додати"))
            continue
        if row.price is None or row.price <= 0:
            report.errors.append(RowError(row.line, f"Новий товар «{row.name}» без ціни — не додано"))
            continue

        product = models.get(row.model_id) if row.model_id is not None else new_by_name.get(row.name.casefold())
        if product is None:
            slug = _unique_slug(slugify(row.name), slugs)
            product = Product(
                name=row.name, slug=slug, is_published=False, torgsoft_model_id=row.model_id,
                category_id=await _guess_category(session, row.name, guesses),
            )
            session.add(product)
            report.created_products += 1
            report.new_products.append(row.name)
            if row.model_id is not None:
                models[row.model_id] = product
            else:
                new_by_name[row.name.casefold()] = product
        variant = Variant(
            sku=row.sku, barcode=row.barcode, color=row.color, size=row.size,
            price=row.price, stock=row.stock, torgsoft_id=row.torgsoft_id,
        )
        product.variants.append(variant)
        report.created_variants += 1
        if row.torgsoft_id is not None:
            by_tid[row.torgsoft_id] = variant

    if zero_missing:
        for v in variants:
            if v.id not in seen and v.stock > 0:
                report.changes.append(Change(_label(v), v.sku, stock=(v.stock, 0)))
                v.stock = 0
                report.zeroed += 1

    report.reserved = await _reserved(session, seen)

    if apply:
        await session.commit()
    else:
        await session.rollback()
    return report


async def _reserved(session: AsyncSession, variant_ids: set[int]) -> list[Reserved]:
    """Оплачені, але не відправлені замовлення з товарами з файлу: якщо продаж ще не проведено
    в Торгсофті, файл повертає ці штуки в залишок — менеджер має знати про це."""
    if not variant_ids:
        return []
    rows = await session.execute(
        select(Variant, OrderItem.qty, Order.number)
        .join(OrderItem, OrderItem.variant_id == Variant.id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Variant.id.in_(variant_ids), Order.status.in_([OrderStatus.paid, OrderStatus.processing]))
        .options(selectinload(Variant.product))
        .order_by(Variant.id, Order.number)
    )
    by_variant: dict[int, Reserved] = {}
    for variant, qty, number in rows:
        r = by_variant.setdefault(variant.id, Reserved(_label(variant), 0, []))
        r.qty += qty
        r.orders.append(number)
    return list(by_variant.values())


def _label(v: Variant) -> str:
    return f"{v.product.name} / {v}"


def _update(variant: Variant, row: StockRow, report: ImportReport, by_tid: dict[int, Variant]) -> None:
    change = Change(_label(variant), variant.sku)
    if variant.stock != row.stock:
        change.stock = (variant.stock, row.stock)
        variant.stock = row.stock
    if row.price is not None and row.price > 0 and variant.price != row.price:
        change.price = (variant.price, row.price)
        variant.price = row.price
    # Знайшли за артикулом/штрихкодом — запам'ятовуємо код Торгсофту для наступних разів.
    if variant.torgsoft_id is None and row.torgsoft_id is not None and row.torgsoft_id not in by_tid:
        variant.torgsoft_id = row.torgsoft_id
        by_tid[row.torgsoft_id] = variant
    if change.stock or change.price:
        report.updated += 1
        report.changes.append(change)
    else:
        report.unchanged += 1


def _unique_slug(base: str, taken: set[str]) -> str:
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    taken.add(slug)
    return slug
