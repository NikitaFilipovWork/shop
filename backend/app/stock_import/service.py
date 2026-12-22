"""Застосування файла залишків до бази.

- Знайдений товар (за кодом Торгсофту → артикулом → штрихкодом): оновлюємо залишок і ціну.
- Новий товар: додаємо ПРИХОВАНИМ (is_published=False): що продавати на сайті, вирішує менеджер.
  Кольори однієї моделі Торгсофту (ModelGoodID) стають варіантами одного товару.
- Продажі сайту, яких у Торгсофті ще не провели, віднімаємо: файл про них не знає.
- apply=False — «Перевірити»: рахуємо зміни, але нічого не зберігаємо.
"""

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Category, Order, OrderItem, Product, Variant
from app.services.stock import HELD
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
    """Продано на сайті, але ще не проведено в Торгсофті: ці штуки відняли від залишку з файла."""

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
        cache["categories"] = [(c.id, c.name.casefold()) for c in await session.scalars(select(Category).order_by(Category.sort_order, Category.id))]
    words = name.casefold().replace("-", " ").split()
    for word_starts, category_starts in CATEGORY_HINTS:
        if any(w.startswith(word_starts) for w in words):
            for cid, cname in cache["categories"]:
                if cname.startswith(category_starts):
                    return cid
    return None


def _key(row: StockRow) -> tuple:
    if row.torgsoft_id is not None:
        return (row.torgsoft_id,)
    # Артикул часто один на всю модель, а кольори розрізняє штрихкод — тож лише разом.
    return (row.sku, row.barcode, _low(row.color), _low(row.size))


def _low(text: str | None) -> str:
    return (text or "").strip().casefold()


class AmbiguousSku(Exception):
    """Артикул мають кілька варіантів, і з рядка файла не зрозуміло, який саме."""


class Finder:
    """Пошук товару з файла в базі: код Торгсофту → артикул (якщо він один) → штрихкод."""

    def __init__(self, variants: list[Variant], rows: list[StockRow]):
        self.by_tid = {v.torgsoft_id: v for v in variants if v.torgsoft_id is not None}
        self.by_barcode = {v.barcode: v for v in variants if v.barcode}
        self.by_sku: dict[str, list[Variant]] = {}
        for v in variants:
            if v.sku:
                self.by_sku.setdefault(v.sku, []).append(v)
        self.sku_rows = Counter(r.sku for r in rows if r.sku)

    def find(self, row: StockRow) -> Variant | None:
        if row.torgsoft_id is not None and row.torgsoft_id in self.by_tid:
            return self.by_tid[row.torgsoft_id]
        same_sku = self.by_sku.get(row.sku, []) if row.sku else []
        if len(same_sku) == 1 and self.sku_rows[row.sku] == 1:
            return same_sku[0]
        if row.barcode and row.barcode in self.by_barcode:
            return self.by_barcode[row.barcode]
        if not same_sku:
            return None
        return self._by_color(row, same_sku)

    def _by_color(self, row: StockRow, same_sku: list[Variant]) -> Variant | None:
        """Той самий артикул у кількох кольорів: розрізняємо за кольором і розміром."""
        if not row.color and not row.size:
            if row.barcode:
                return None  # новий штрихкод цієї моделі — новий варіант
            raise AmbiguousSku
        for v in same_sku:
            barcodes_clash = v.barcode and row.barcode and v.barcode != row.barcode
            if not barcodes_clash and (_low(v.color), _low(v.size)) == (_low(row.color), _low(row.size)):
                return v
        return None

    def siblings(self, row: StockRow) -> Product | None:
        """Товар, до якого додати новий колір: з тим самим артикулом."""
        same_sku = self.by_sku.get(row.sku, []) if row.sku else []
        return same_sku[0].product if same_sku else None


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

    stmt = select(Variant).options(selectinload(Variant.product)).order_by(Variant.id)
    if apply:
        # Оплата, що прийде під час імпорту, почекає й спише товар уже від нового залишку.
        stmt = stmt.with_for_update()
    variants = list(await session.scalars(stmt))
    rows = _merge_duplicates(parsed.items)
    finder = Finder(variants, rows)
    by_tid = finder.by_tid
    reserved = await _site_sales(session)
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

    for row in rows:
        try:
            variant = finder.find(row)
        except AmbiguousSku:
            message = f"Артикул «{row.sku}» мають кілька кольорів — додайте у файл штрихкод, код товару або колір"
            report.errors.append(RowError(row.line, message))
            continue
        if variant is not None:
            seen.add(variant.id)
            if sold := reserved.get(variant.id):
                row.stock = max(0, row.stock - sold.qty)
                report.reserved.append(sold)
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
            product = finder.siblings(row)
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

    if apply:
        await session.commit()
    else:
        await session.rollback()
    return report


async def _site_sales(session: AsyncSession) -> dict[int, Reserved]:
    """Списано за замовленнями сайту, яких ще не провели в Торгсофті: у його файлі ці штуки ще «на складі»."""
    rows = await session.execute(
        select(Variant, OrderItem.taken, Order.number)
        .join(OrderItem, OrderItem.variant_id == Variant.id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.in_torgsoft.is_(False), Order.status.in_(HELD), OrderItem.taken > 0)
        .options(selectinload(Variant.product))
        .order_by(Variant.id, Order.number)
    )
    by_variant: dict[int, Reserved] = {}
    for variant, qty, number in rows:
        r = by_variant.setdefault(variant.id, Reserved(_label(variant), 0, []))
        r.qty += qty
        r.orders.append(number)
    return by_variant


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
