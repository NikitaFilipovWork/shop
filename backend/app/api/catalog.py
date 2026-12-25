from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app import ratelimit
from app.config import settings
from app.db import get_session
from app.schemas.catalog import (
    MAX_ID,
    CategoryOut,
    DbId,
    Facets,
    ProductDetail,
    ProductListItem,
    ProductPage,
    Showcase,
    VariantBrief,
)
from app.schemas.orders import Email
from app.services import alerts, catalog
from app.services.catalog import ProductFilters, SortOption

router = APIRouter(tags=["catalog"])

Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("/categories")
async def categories(session: Session) -> list[CategoryOut]:
    return await catalog.list_categories(session)


@router.get("/showcase")
async def showcase(session: Session) -> Showcase:
    """Головна сторінка: плитки розділів і товари для набору «Зберіть рюкзак»."""
    return await catalog.showcase(session)


@router.get("/products")
async def products(
    session: Session,
    category: str | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Пошук за назвою")] = None,
    min_price: Annotated[Decimal | None, Query(ge=0, le=10_000_000)] = None,
    max_price: Annotated[Decimal | None, Query(ge=0, le=10_000_000)] = None,
    color: Annotated[list[str], Query(description="Можна кілька: ?color=Синій&color=Рожевий")] = [],  # noqa: B006
    brand: Annotated[list[str], Query()] = [],  # noqa: B006
    in_stock: bool = False,
    featured: bool = False,
    ids: Annotated[str | None, Query(max_length=600, description="«Обране» й «Ви переглядали»: 12,5,40")] = None,
    sort: SortOption = "popular",
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=60)] = 24,
) -> ProductPage:
    filters = ProductFilters(
        category=category,
        q=q,
        min_price=min_price,
        max_price=max_price,
        colors=color,
        brands=brand,
        in_stock=in_stock,
        featured=featured,
        # Якщо ids передали, але жодного правильного — порожній список, а не весь каталог.
        ids=[int(i) for i in (ids or "").split(",") if i.strip().isdecimal() and int(i) <= MAX_ID][:60] or ([0] if ids is not None else []),
    )
    return await catalog.list_products(session, filters, sort, page, page_size)


# Объявлен до /products/{slug}, иначе «filters» примется за slug товара.
@router.get("/products/filters")
async def product_filters(
    session: Session, category: str | None = None, q: Annotated[str | None, Query(max_length=100)] = None
) -> Facets:
    return await catalog.product_facets(session, category, q)


@router.get("/products/{slug}")
async def product_detail(session: Session, slug: str) -> ProductDetail:
    product = await catalog.get_product(session, slug)
    if product is None:
        raise HTTPException(status_code=404, detail="Товар не знайдено")
    return product


@router.get("/products/{slug}/related")
async def related(session: Session, slug: str) -> list[ProductListItem]:
    items = await catalog.related_products(session, slug)
    if items is None:
        raise HTTPException(status_code=404, detail="Товар не знайдено")
    return items


@router.get("/products/{slug}/together")
async def together(session: Session, slug: str) -> list[ProductListItem]:
    items = await catalog.bought_together(session, slug)
    if items is None:
        raise HTTPException(status_code=404, detail="Товар не знайдено")
    return items


@router.get("/variants")
async def variants(
    session: Session, ids: Annotated[list[DbId], Query(max_length=100, description="?ids=1&ids=2")] = []  # noqa: B006
) -> list[VariantBrief]:
    """Актуальні ціни й залишки для кошика."""
    return await catalog.variants_brief(session, ids)


class NotifyIn(BaseModel):
    email: Email


@router.post("/variants/{variant_id}/notify", status_code=204)
async def notify_when_available(session: Session, variant_id: DbId, data: NotifyIn, request: Request) -> None:
    """«Повідомити, коли з'явиться»: один лист, коли варіант знову буде в наявності."""
    if not settings.smtp_host:
        raise HTTPException(status_code=503, detail="Сповіщення тимчасово недоступні")
    if not ratelimit.stock_alerts.hit(ratelimit.client_ip(request)):
        raise HTTPException(status_code=429, detail="Забагато запитів. Спробуйте за кілька хвилин.")
    if not await alerts.subscribe(session, variant_id, data.email):
        raise HTTPException(status_code=404, detail="Товар не знайдено")
