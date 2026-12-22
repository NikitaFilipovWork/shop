"""Запросы к каталогу: список с фильтрами, фасеты, карточка товара.

Покупателю видны только опубликованные товары (is_published) хотя бы с одним вариантом.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Category, Product, Variant
from app.schemas.catalog import (
    CategoryOut,
    CategoryRef,
    ColorOut,
    Facets,
    ImageOut,
    ProductDetail,
    ProductListItem,
    ProductPage,
    SpecOut,
    VariantOut,
)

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


def _published() -> Select:
    return select(Product).where(Product.is_published.is_(True))


def _apply_category(stmt: Select, category: str | None) -> Select:
    if category:
        stmt = stmt.join(Category, Product.category_id == Category.id).where(Category.slug == category)
    return stmt


async def list_categories(session: AsyncSession) -> list[CategoryOut]:
    # Категорії без товарів на сайті не показуємо: групи з Vivat створюються ще для прихованих товарів.
    visible = Category.products.any(Product.is_published.is_(True))
    rows = await session.scalars(select(Category).where(visible).order_by(Category.sort_order, Category.name))
    return [CategoryOut(id=c.id, name=c.name, slug=c.slug, parent_id=c.parent_id) for c in rows]


async def list_products(
    session: AsyncSession, f: ProductFilters, sort: SortOption, page: int, page_size: int
) -> ProductPage:
    totals = _variant_totals()
    stmt = _published().join(totals, totals.c.product_id == Product.id)
    stmt = _apply_category(stmt, f.category)

    if f.q:
        stmt = stmt.where(Product.name_search.contains(f.q.strip().casefold(), autoescape=True))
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

    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    order = {
        "popular": (Product.is_featured.desc(), Product.id.desc()),
        "price_asc": (totals.c.min_price.asc(), Product.id.asc()),
        "price_desc": (totals.c.min_price.desc(), Product.id.desc()),
        "new": (Product.id.desc(),),
    }[sort]
    stmt = (
        stmt.order_by(*order)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category))
    )
    products = (await session.scalars(stmt)).all()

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
        image=p.images[0].url if p.images else None,
        is_featured=p.is_featured,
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
        images=[ImageOut(url=i.url, variant_id=i.variant_id) for i in p.images],
        specs=[SpecOut(**s) for s in p.specs],
        video_url=p.video_url,
    )
