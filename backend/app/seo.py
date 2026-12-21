"""SEO для сайту на React: заголовок, опис, картинка й розмітка Product для кожної сторінки.

Пошуковики й месенджери (Viber, Telegram, Facebook) не завжди виконують JavaScript, тож nginx
вставляє в index.html «голову» сторінки, яку віддає GET /api/seo/head?path=/product/... (SSI).
Тут же sitemap.xml і robots.txt.
"""

import json
from decimal import Decimal
from html import escape
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import get_session
from app.models import Category, Product

Session = Annotated[AsyncSession, Depends(get_session)]

api = APIRouter(prefix="/api/seo", include_in_schema=False)
root = APIRouter(include_in_schema=False)

# Сторінки, яким не місце в пошуку: кошик, оформлення, особисті замовлення.
PRIVATE = ("/cart", "/checkout", "/order/", "/orders")
DESCRIPTION = "Рюкзаки, сумки, пенали, пляшки для води й термоси з доставкою Новою Поштою по всій Україні."


def _abs(path: str) -> str:
    return settings.site_url.rstrip("/") + path


def _money(value: Decimal) -> str:
    return f"{value:,.0f}".replace(",", " ")


def _render(
    title: str,
    description: str,
    canonical: str | None = None,
    image: str | None = None,
    og_type: str = "website",
    noindex: bool = False,
    data: dict | None = None,
) -> str:
    e = lambda s: escape(s, quote=True)  # noqa: E731
    tags = [f"<title>{e(title)}</title>", f'<meta name="description" content="{e(description)}">']
    if noindex:
        tags.append('<meta name="robots" content="noindex">')
    if canonical:
        tags.append(f'<link rel="canonical" href="{e(canonical)}">')
        tags.append(f'<meta property="og:url" content="{e(canonical)}">')
    tags += [
        f'<meta property="og:site_name" content="{e(settings.shop_name)}">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(description)}">',
        f'<meta property="og:type" content="{og_type}">',
        '<meta property="og:locale" content="uk_UA">',
    ]
    if image:
        tags.append(f'<meta property="og:image" content="{e(image)}">')
        tags.append('<meta name="twitter:card" content="summary_large_image">')
    if data:
        # «</» у JSON екрануємо, щоб текст товару не міг закрити тег script.
        payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
        tags.append(f'<script type="application/ld+json">{payload}</script>')
    return "\n".join(tags) + "\n"


def _default(noindex: bool = False, canonical: str | None = None) -> str:
    return _render(
        f"{settings.shop_name} — рюкзаки, пенали, пляшки й термоси", DESCRIPTION, canonical=canonical, noindex=noindex
    )


def _cut(text: str, limit: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


async def _product(session: AsyncSession, slug: str) -> str:
    p = await session.scalar(
        select(Product)
        .where(Product.slug == slug, Product.is_published.is_(True))
        .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category))
    )
    if p is None or not p.variants:
        return _render(f"Сторінку не знайдено | {settings.shop_name}", DESCRIPTION, noindex=True)

    prices = sorted(v.price for v in p.variants)
    in_stock = any(v.stock > 0 for v in p.variants)
    url = _abs(f"/product/{p.slug}")
    images = [_abs(i.url) if i.url.startswith("/") else i.url for i in p.images]
    price_text = _money(prices[0]) if prices[0] == prices[-1] else f"від {_money(prices[0])}"
    description = _cut(p.description) if p.description.strip() else (
        f"{p.name} за {price_text} грн. {'В наявності' if in_stock else 'Немає в наявності'}. "
        "Доставка Новою Поштою по Україні, оплата карткою."
    )
    availability = "https://schema.org/InStock" if in_stock else "https://schema.org/OutOfStock"
    if prices[0] == prices[-1]:
        offers = {"@type": "Offer", "price": f"{prices[0]:.2f}"}
    else:
        offers = {"@type": "AggregateOffer", "lowPrice": f"{prices[0]:.2f}", "highPrice": f"{prices[-1]:.2f}",
                  "offerCount": len(p.variants)}
    offers |= {"priceCurrency": "UAH", "availability": availability, "url": url}
    data = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": p.name,
        "description": description,
        "url": url,
        "offers": offers,
    }
    if images:
        data["image"] = images
    if p.brand:
        data["brand"] = {"@type": "Brand", "name": p.brand}
    if len(p.variants) == 1 and p.variants[0].sku:
        data["sku"] = p.variants[0].sku
    if p.category:
        data["category"] = p.category.name
    return _render(
        f"{p.name} — купити за {price_text} грн | {settings.shop_name}",
        description,
        canonical=url,
        image=images[0] if images else None,
        og_type="product",
        data=data,
    )


async def _category(session: AsyncSession, slug: str) -> str:
    c = await session.scalar(select(Category).where(Category.slug == slug))
    if c is None:
        return _render(f"Сторінку не знайдено | {settings.shop_name}", DESCRIPTION, noindex=True)
    return _render(
        f"{c.name} — купити в інтернет-магазині | {settings.shop_name}",
        f"{c.name} з доставкою Новою Поштою по Україні. Ціни, фото, наявність — {settings.shop_name}.",
        canonical=_abs(f"/catalog/{c.slug}"),
    )


@api.get("/head", response_class=HTMLResponse)
async def head(
    session: Session, path: Annotated[str, Query(max_length=300)] = "/", q: Annotated[str, Query(max_length=1)] = ""
) -> str:
    """path — адреса сторінки без параметрів, q=1 — у адресі були параметри (?q=…, ?sort=…)."""
    parts = urlsplit(path + ("?_" if q else ""))
    route = parts.path or "/"
    if route.startswith(PRIVATE):
        return _default(noindex=True)
    if route.startswith("/product/"):
        return await _product(session, route.removeprefix("/product/").strip("/"))
    if route.startswith("/catalog/"):
        if parts.query:  # фільтри й сортування — дублі сторінки категорії
            return _default(noindex=True)
        return await _category(session, route.removeprefix("/catalog/").strip("/"))
    if route.rstrip("/") == "/catalog":
        return _default(noindex=bool(parts.query), canonical=_abs("/catalog"))
    if route == "/":
        return _default(canonical=_abs("/"))
    return _default()


@root.get("/sitemap.xml")
async def sitemap(session: Session) -> Response:
    paths = ["/", "/catalog", "/delivery", "/returns", "/contacts"]
    paths += [f"/catalog/{slug}" for slug in await session.scalars(select(Category.slug).order_by(Category.sort_order))]
    paths += [
        f"/product/{slug}"
        for slug in await session.scalars(select(Product.slug).where(Product.is_published.is_(True)).order_by(Product.id))
    ]
    urls = "".join(f"<url><loc>{escape(_abs(p))}</loc></url>" for p in paths)
    xml = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n'
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})


@root.get("/robots.txt", response_class=PlainTextResponse)
async def robots() -> str:
    lines = ["User-agent: *"] + [f"Disallow: {p}" for p in ("/admin", "/api/", "/cart", "/checkout", "/order/", "/orders")]
    return "\n".join(lines + ["", f"Sitemap: {_abs('/sitemap.xml')}", ""])
