"""Запросы к каталогу: список с фильтрами, фасеты, карточка товара.

Покупателю видны только опубликованные товары (is_published) хотя бы с одним вариантом.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import media
from app.models import Category, Order, OrderItem, OrderStatus, Product, Variant
from app.schemas.catalog import (
    CategoryOut,
    CategoryRef,
    ColorOut,
    Facets,
    ImageOut,
    ProductDetail,
    ProductListItem,
    ProductPage,
    VariantBrief,
    VariantOut,
)

# Замовлення, які вважаємо продажем (для сортування «Популярні»).
SOLD_STATUSES = (OrderStatus.paid, OrderStatus.processing, OrderStatus.shipped, OrderStatus.completed)

SortOption = Literal["popular", "price_asc", "price_desc", "new"]


@dataclass
class ProductFilters:
    category: str | None = None
    q: str | None = None
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    colors: list[str] = field(default_factory=list)
    brands: list[str] = field(default_factory=list)
    in_stock: bool = False
    featured: bool = False
    ids: list[int] = field(default_factory=list)  # «Ви переглядали»: саме ці товари, у цьому порядку


# Агрегаты по вариантам: минимальная цена и суммарный остаток товара.
def _variant_totals():
    return (
        select(
            Variant.product_id.label("product_id"),
            func.min(Variant.price).label("min_price"),
            func.sum(Variant.stock).label("total_stock"),
        )
        .group_by(Variant.product_id)
        .subquery()
    )


def _sales():
    """Скільки штук кожного товару продано (оплачені замовлення)."""
    return (
        select(Variant.product_id.label("product_id"), func.sum(OrderItem.qty).label("sold"))
        .join(OrderItem, OrderItem.variant_id == Variant.id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.status.in_(SOLD_STATUSES))
        .group_by(Variant.product_id)
        .subquery()
    )


def _search(stmt: Select, q: str) -> Select:
    """Кожне слово запиту має знайтися в назві, бренді, артикулі або штрихкоді — у будь-якому порядку."""
    for word in q.casefold().split()[:8]:
        stmt = stmt.where(
            or_(
                Product.name_search.contains(word, autoescape=True),
                func.lower(Product.brand).contains(word, autoescape=True),
                Product.variants.any(
                    or_(
                        func.lower(Variant.sku).contains(word, autoescape=True),
                        Variant.barcode == word,
                    )
                ),
            )
        )
    return stmt


def _published() -> Select:
    return select(Product).where(Product.is_published.is_(True))


def _apply_category(stmt: Select, category: str | None) -> Select:
    if category:
        stmt = stmt.join(Category, Product.category_id == Category.id).where(Category.slug == category)
    return stmt


async def list_categories(session: AsyncSession) -> list[CategoryOut]:
    rows = await session.scalars(select(Category).order_by(Category.sort_order, Category.name))
    return [CategoryOut(id=c.id, name=c.name, slug=c.slug, parent_id=c.parent_id) for c in rows]


async def list_products(
    session: AsyncSession, f: ProductFilters, sort: SortOption, page: int, page_size: int
) -> ProductPage:
    totals = _variant_totals()
    stmt = _published().join(totals, totals.c.product_id == Product.id)
    stmt = _apply_category(stmt, f.category)

    if f.q:
        stmt = _search(stmt, f.q)
    if f.min_price is not None:
        stmt = stmt.where(totals.c.min_price >= f.min_price)
    if f.max_price is not None:
        stmt = stmt.where(totals.c.min_price <= f.max_price)
    if f.colors:
        stmt = stmt.where(Product.variants.any(Variant.color.in_(f.colors)))
    if f.brands:
        stmt = stmt.where(Product.brand.in_(f.brands))
    if f.in_stock:
        stmt = stmt.where(totals.c.total_stock > 0)
    if f.featured:
        stmt = stmt.where(Product.is_featured.is_(True))
    if f.ids:
        stmt = stmt.where(Product.id.in_(f.ids))

    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    sales = _sales()
    stmt = stmt.outerjoin(sales, sales.c.product_id == Product.id)
    # Як у великих магазинах: те, чого немає в наявності, — завжди в кінці списку.
    in_stock_first = case((totals.c.total_stock > 0, 0), else_=1)
    order = {
        "popular": (Product.is_featured.desc(), func.coalesce(sales.c.sold, 0).desc(), Product.id.desc()),
        "price_asc": (totals.c.min_price.asc(), Product.id.asc()),
        "price_desc": (totals.c.min_price.desc(), Product.id.desc()),
        "new": (Product.id.desc(),),
    }[sort]
    stmt = (
        stmt.order_by(in_stock_first, *order)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category))
    )
    products = (await session.scalars(stmt)).all()
    if f.ids:
        products = sorted(products, key=lambda p: f.ids.index(p.id))

    return ProductPage(items=[_to_list_item(p) for p in products], total=total, page=page, page_size=page_size)


def _to_list_item(p: Product) -> ProductListItem:
    cheapest = min(p.variants, key=lambda v: v.price)
    stock = sum(v.stock for v in p.variants)
    colors: dict[str, ColorOut] = {}
    for v in p.variants:
        if v.color and v.color not in colors:
            colors[v.color] = ColorOut(name=v.color, hex=v.color_hex)
    return ProductListItem(
        id=p.id,
        slug=p.slug,
        name=p.name,
        brand=p.brand,
        category_slug=p.category.slug if p.category else None,
        price=cheapest.price,
        old_price=cheapest.old_price,
        in_stock=stock > 0,
        stock=stock,
        colors=list(colors.values()),
        image=media.thumb_url(p.images[0].url) if p.images else None,
        is_featured=p.is_featured,
        # Один варіант — покупець може додати товар у кошик прямо зі списку.
        variant_id=p.variants[0].id if len(p.variants) == 1 else None,
    )


async def product_facets(session: AsyncSession, category: str | None) -> Facets:
    product_ids = _apply_category(_published(), category).with_only_columns(Product.id).subquery()

    brands = await session.scalars(
        select(Product.brand)
        .where(Product.id.in_(select(product_ids)), Product.brand.is_not(None))
        .distinct()
        .order_by(Product.brand)
    )
    in_scope = Variant.product_id.in_(select(product_ids))
    color_rows = await session.execute(
        select(Variant.color, func.max(Variant.color_hex))
        .where(in_scope, Variant.color.is_not(None))
        .group_by(Variant.color)
        .order_by(Variant.color)
    )
    min_price, max_price = (await session.execute(select(func.min(Variant.price), func.max(Variant.price)).where(in_scope))).one()

    return Facets(
        brands=list(brands),
        colors=[ColorOut(name=name, hex=hex_) for name, hex_ in color_rows],
        min_price=min_price,
        max_price=max_price,
    )


async def get_product(session: AsyncSession, slug: str) -> ProductDetail | None:
    p = await session.scalar(
        _published()
        .where(Product.slug == slug)
        .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category))
    )
    if p is None or not p.variants:
        return None
    return ProductDetail(
        id=p.id,
        slug=p.slug,
        name=p.name,
        description=p.description,
        brand=p.brand,
        category=CategoryRef(name=p.category.name, slug=p.category.slug) if p.category else None,
        variants=[
            VariantOut(
                id=v.id,
                sku=v.sku,
                color=v.color,
                color_hex=v.color_hex,
                size=v.size,
                price=v.price,
                old_price=v.old_price,
                stock=v.stock,
                in_stock=v.stock > 0,
            )
            for v in p.variants
        ],
        images=[ImageOut(url=i.url, thumb=media.thumb_url(i.url), variant_id=i.variant_id) for i in p.images],
    )


def variant_label(v: Variant) -> str:
    return " / ".join(p for p in (v.color, v.size) if p)


async def variants_brief(session: AsyncSession, ids: list[int]) -> list[VariantBrief]:
    """Актуальні ціна й залишок для кошика: ціни могли змінитися після імпорту з Торгсофту."""
    rows = await session.scalars(
        select(Variant)
        .join(Product)
        .where(Variant.id.in_(ids), Product.is_published.is_(True))
        .options(selectinload(Variant.product).selectinload(Product.images))
        .order_by(Variant.id)
    )
    result = []
    for v in rows:
        images = v.product.images
        image = next((i for i in images if i.variant_id == v.id), images[0] if images else None)
        result.append(
            VariantBrief(
                id=v.id,
                product_slug=v.product.slug,
                name=v.product.name,
                label=variant_label(v),
                price=v.price,
                old_price=v.old_price,
                stock=v.stock,
                image=media.thumb_url(image.url) if image else None,
            )
        )
    return result


async def related_products(session: AsyncSession, slug: str, limit: int = 8) -> list[ProductListItem] | None:
    """Схожі товари: та сама категорія, лише в наявності. None — товару немає."""
    product = await session.scalar(_published().where(Product.slug == slug))
    if product is None:
        return None
    if product.category_id is None:
        return []
    totals = _variant_totals()
    stmt = (
        _published()
        .join(totals, totals.c.product_id == Product.id)
        .where(Product.category_id == product.category_id, Product.id != product.id, totals.c.total_stock > 0)
        .order_by(Product.is_featured.desc(), Product.id.desc())
        .limit(limit)
        .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category))
    )
    return [_to_list_item(p) for p in await session.scalars(stmt)]
