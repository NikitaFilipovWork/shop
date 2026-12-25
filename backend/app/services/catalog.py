"""Запросы к каталогу: список с фильтрами, фасеты, карточка товара.

Покупателю видны только опубликованные товары (is_published) хотя бы с одним вариантом.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import media, search
from app.colors import color_hex
from app.config import settings
from app.models import Category, Order, OrderItem, OrderStatus, Product, Variant
from app.schemas.catalog import (
    CategoryOut,
    CategoryRef,
    ColorOut,
    Facets,
    ImageOut,
    Offer,
    ProductDetail,
    ProductListItem,
    ProductPage,
    Showcase,
    ShowcaseCategory,
    ShowcaseItem,
    SpecOut,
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


def sellable(variants: list[Variant]) -> list[Variant]:
    """Варіанти, за якими рахуємо ціну товару: ті, що є в наявності; якщо немає жодного — усі."""
    return [v for v in variants if v.stock > 0] or list(variants)


# Агрегаты по вариантам: цена, за которую товар можно купить (см. sellable), и суммарный остаток.
def _variant_totals():
    return (
        select(
            Variant.product_id.label("product_id"),
            func.coalesce(func.min(case((Variant.stock > 0, Variant.price))), func.min(Variant.price)).label("min_price"),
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
    """Кожне слово запиту має знайтися в назві, бренді, кольорі, категорії, артикулі чи штрихкоді — у будь-якому порядку."""
    for word in search.words(q):
        conditions = [
            Product.variants.any(
                or_(func.lower(Variant.sku).contains(word.casefold(), autoescape=True), Variant.barcode == word)
            )
        ]
        for form in search.alternatives(word):
            conditions += [
                Product.name_search.contains(form, autoescape=True),
                func.lower(Product.brand).contains(form, autoescape=True),
                Product.variants.any(func.lower(Variant.color).contains(form, autoescape=True)),
                Product.category.has(func.lower(Category.name).contains(form, autoescape=True)),
            ]
        stmt = stmt.where(or_(*conditions))
    return stmt


def _published() -> Select:
    return select(Product).where(Product.is_published.is_(True))


async def _subtree(session: AsyncSession, slug: str) -> set[int]:
    """Категорія разом із підкатегоріями. Випадкове коло в батьківських категоріях не страшне."""
    rows = (await session.execute(select(Category.id, Category.slug, Category.parent_id))).all()
    return _descendants(rows, {cid for cid, cslug, _parent in rows if cslug == slug})


def _descendants(rows, ids: set[int]) -> set[int]:
    grown = True
    while grown:
        children = {cid for cid, _slug, parent in rows if parent in ids} - ids
        ids |= children
        grown = bool(children)
    return ids


async def _in_category(session: AsyncSession, stmt: Select, category: str | None) -> Select:
    if category:
        stmt = stmt.where(Product.category_id.in_(await _subtree(session, category)))
    return stmt


async def visible_categories(session: AsyncSession) -> list[Category]:
    """Категорії для меню й карти сайту: лише ті, де (або в підкатегоріях) є що показати."""
    categories = list(await session.scalars(select(Category).order_by(Category.sort_order, Category.name)))
    parents = {c.id: c.parent_id for c in categories}
    visible: set[int] = set()
    for cid in await session.scalars(
        select(Product.category_id)
        .where(Product.is_published.is_(True), Product.category_id.is_not(None), Product.variants.any())
        .distinct()
    ):
        while cid is not None and cid not in visible:
            visible.add(cid)
            cid = parents.get(cid)
    return [c for c in categories if c.id in visible]


async def list_categories(session: AsyncSession) -> list[CategoryOut]:
    return [
        CategoryOut(id=c.id, name=c.name, slug=c.slug, parent_id=c.parent_id) for c in await visible_categories(session)
    ]


async def list_products(
    session: AsyncSession, f: ProductFilters, sort: SortOption, page: int, page_size: int
) -> ProductPage:
    totals = _variant_totals()
    stmt = _published().join(totals, totals.c.product_id == Product.id)
    stmt = await _in_category(session, stmt, f.category)

    if f.q:
        stmt = _search(stmt, f.q)
    if f.min_price is not None:
        stmt = stmt.where(totals.c.min_price >= f.min_price)
    if f.max_price is not None:
        stmt = stmt.where(totals.c.min_price <= f.max_price)
    if f.colors:
        color = Variant.color.in_(f.colors)
        stmt = stmt.where(Product.variants.any(color & (Variant.stock > 0) if f.in_stock else color))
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
    offers = sellable(p.variants)
    cheapest = min(offers, key=lambda v: v.price)
    stock = sum(v.stock for v in p.variants)
    colors: dict[str, ColorOut] = {}
    for v in p.variants:
        if v.color and v.color not in colors:
            colors[v.color] = ColorOut(name=v.color, hex=color_hex(v.color, v.color_hex))
    return ProductListItem(
        id=p.id,
        slug=p.slug,
        name=p.name,
        brand=p.brand,
        category_slug=p.category.slug if p.category else None,
        price=cheapest.price,
        price_from=any(v.price != cheapest.price for v in offers),
        old_price=cheapest.old_price,
        in_stock=stock > 0,
        stock=stock,
        colors=list(colors.values()),
        image=media.thumb_url(p.images[0].url) if p.images else None,
        is_featured=p.is_featured,
        # Один варіант — покупець може додати товар у кошик прямо зі списку.
        variant_id=p.variants[0].id if len(p.variants) == 1 else None,
    )


SHOWCASE_ITEMS = 16  # товарів на розділ: досить, щоб було з чого обирати, і відповідь лишається легкою


def _to_showcase_item(p: Product) -> ShowcaseItem:
    v = min((v for v in p.variants if v.stock > 0), key=lambda v: v.price)
    photo = next((i for i in p.images if i.variant_id == v.id), p.images[0]).url
    return ShowcaseItem(
        **_to_list_item(p).model_dump(),
        offer=Offer(
            variant_id=v.id,
            label=variant_label(v),
            price=v.price,
            old_price=v.old_price,
            stock=v.stock,
            image=media.thumb_url(photo),
            photo=photo,
        ),
    )


async def showcase(session: AsyncSession) -> Showcase:
    """Розділи для головної. Один запит по товарах на всі розділи, тож кількість запитів не залежить від їх числа."""
    categories = await visible_categories(session)
    rows = [(c.id, c.slug, c.parent_id) for c in categories]
    visible = {c.id for c in categories}
    tops = [c for c in categories if c.parent_id not in visible]
    top_of = {cid: c.id for c in tops for cid in _descendants(rows, {c.id})}
    if not top_of:
        return Showcase(categories=[])

    department = case(top_of, value=Product.category_id)
    counts = dict(
        (
            await session.execute(
                select(department, func.count())
                .where(Product.is_published.is_(True), Product.category_id.in_(top_of), Product.variants.any())
                .group_by(department)
            )
        ).all()
    )
    sales = _sales()
    popular = (Product.is_featured.desc(), func.coalesce(sales.c.sold, 0).desc(), Product.id.desc())
    ranked = (
        select(Product.id, func.row_number().over(partition_by=department, order_by=popular).label("place"))
        .outerjoin(sales, sales.c.product_id == Product.id)
        .where(
            Product.is_published.is_(True),
            Product.category_id.in_(top_of),
            Product.variants.any(Variant.stock > 0),
            Product.images.any(),
        )
        .subquery()
    )
    products = await session.scalars(
        select(Product)
        .join(ranked, ranked.c.id == Product.id)
        .where(ranked.c.place <= SHOWCASE_ITEMS)
        .order_by(ranked.c.place)
        .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category))
    )
    items: dict[int, list[ShowcaseItem]] = {c.id: [] for c in tops}
    for p in products:
        items[top_of[p.category_id]].append(_to_showcase_item(p))
    return Showcase(
        categories=[ShowcaseCategory(name=c.name, slug=c.slug, count=counts.get(c.id, 0), items=items[c.id]) for c in tops]
    )


async def product_facets(session: AsyncSession, category: str | None, q: str | None = None) -> Facets:
    stmt = await _in_category(session, _published(), category)
    if q:  # фільтри стосуються знайденого, а не всього магазину
        stmt = _search(stmt, q)
    product_ids = stmt.with_only_columns(Product.id).subquery()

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
        colors=[ColorOut(name=name, hex=color_hex(name, hex_)) for name, hex_ in color_rows],
        min_price=min_price,
        max_price=max_price,
    )


async def get_product(session: AsyncSession, slug: str) -> ProductDetail | None:
    p = await session.scalar(
        _published()
        .where(Product.slug == slug)
        .options(
            selectinload(Product.variants), selectinload(Product.images),
            selectinload(Product.category), selectinload(Product.spin_files),
        )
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
                color_hex=color_hex(v.color, v.color_hex),
                size=v.size,
                price=v.price,
                old_price=v.old_price,
                stock=v.stock,
                in_stock=v.stock > 0,
            )
            for v in p.variants
        ],
        notify_available=bool(settings.smtp_host),
        images=[ImageOut(url=i.url, thumb=media.thumb_url(i.url), variant_id=i.variant_id) for i in p.images],
        specs=[SpecOut(**s) for s in p.specs],
        video_url=p.video_url,
        spin=[f.url for f in p.spin_files if f.kind == "frame"],
        model=next((f.url for f in p.spin_files if f.kind == "model"), None),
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
    """Схожі товари в наявності: спершу та сама категорія, далі — сусідні групи розділу. None — товару немає."""
    product = await session.scalar(_published().where(Product.slug == slug))
    if product is None:
        return None
    if product.category_id is None:
        return []
    # Усе дерево категорій — одним запитом, далі піднімаємося в пам'яті.
    rows = (await session.execute(select(Category.id, Category.slug, Category.parent_id))).all()
    parents = {cid: parent for cid, _slug, parent in rows}
    top = product.category_id
    for _ in range(5):  # до великого розділу; межа — від випадкового кола
        if parents.get(top) is None:
            break
        top = parents[top]
    totals = _variant_totals()
    stmt = (
        _published()
        .join(totals, totals.c.product_id == Product.id)
        .where(Product.category_id.in_(_descendants(rows, {top})), Product.id != product.id, totals.c.total_stock > 0)
        .order_by(
            case((Product.category_id == product.category_id, 0), else_=1),
            Product.is_featured.desc(),
            Product.id.desc(),
        )
        .limit(limit)
        .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category))
    )
    return [_to_list_item(p) for p in await session.scalars(stmt)]


async def bought_together(session: AsyncSession, slug: str, limit: int = 4) -> list[ProductListItem] | None:
    """«Разом купують»: товари з тих самих оплачених замовлень, найчастіші — першими. None — товару немає."""
    product_id = await session.scalar(_published().where(Product.slug == slug).with_only_columns(Product.id))
    if product_id is None:
        return None
    orders = (
        select(OrderItem.order_id)
        .join(Order, Order.id == OrderItem.order_id)
        .join(Variant, Variant.id == OrderItem.variant_id)
        .where(Variant.product_id == product_id, Order.status.in_(SOLD_STATUSES))
    )
    times = (
        select(Variant.product_id.label("product_id"), func.count(OrderItem.order_id.distinct()).label("times"))
        .join(OrderItem, OrderItem.variant_id == Variant.id)
        .where(OrderItem.order_id.in_(orders), Variant.product_id != product_id)
        .group_by(Variant.product_id)
        .subquery()
    )
    stmt = (
        _published()
        .join(times, times.c.product_id == Product.id)
        .where(Product.variants.any(Variant.stock > 0))
        .order_by(times.c.times.desc(), Product.id.desc())
        .limit(limit)
        .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category))
    )
    return [_to_list_item(p) for p in await session.scalars(stmt)]
