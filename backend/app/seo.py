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
from app.services.catalog import sellable, visible_categories

Session = Annotated[AsyncSession, Depends(get_session)]

api = APIRouter(prefix="/api/seo", include_in_schema=False)
root = APIRouter(include_in_schema=False)

# Сторінки, яким не місце в пошуку: кошик, оформлення, особисті замовлення.
PRIVATE = ("/cart", "/checkout", "/order/", "/orders", "/favorites")
# Інформаційні сторінки (див. frontend/src/pages/InfoPages.tsx): свій заголовок і опис у пошуку.
INFO = {
    "/delivery": ("Доставка і оплата", "Доставка Новою Поштою по Україні, самовивіз, {pay}."),
    "/returns": ("Обмін і повернення", "Як обміняти або повернути товар."),
    "/contacts": ("Контакти", "Телефон, адреса й години роботи магазину."),
    "/offer": ("Публічна оферта", "Умови продажу товарів в інтернет-магазині."),
    "/privacy": ("Політика конфіденційності", "Які дані покупця ми зберігаємо й навіщо."),
}
DESCRIPTION = "Рюкзаки, сумки, пенали, пляшки для води й термоси з доставкою Новою Поштою по всій Україні."


def _pay() -> str:
    """Обіцяємо лише ті способи оплати, які справді працюють."""
    ways = [w for w, on in (("карткою онлайн", settings.online_payment), ("при отриманні", settings.cash_on_delivery)) if on]
    return "оплата " + (" або ".join(ways) or "за домовленістю")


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
    if noindex or settings.demo:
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

    prices = sorted(v.price for v in sellable(p.variants))
    in_stock = any(v.stock > 0 for v in p.variants)
    url = _abs(f"/product/{p.slug}")
    images = [_abs(i.url) if i.url.startswith("/") else i.url for i in p.images]
    price_text = _money(prices[0]) if prices[0] == prices[-1] else f"від {_money(prices[0])}"
    description = _cut(p.description) if p.description.strip() else (
        f"{p.name} за {price_text} грн. {'В наявності' if in_stock else 'Немає в наявності'}. "
        f"Доставка Новою Поштою по Україні, {_pay()}."
    )
    availability = "https://schema.org/InStock" if in_stock else "https://schema.org/OutOfStock"
    if prices[0] == prices[-1]:
        offers = {"@type": "Offer", "price": f"{prices[0]:.2f}"}
    else:
        offers = {"@type": "AggregateOffer", "lowPrice": f"{prices[0]:.2f}", "highPrice": f"{prices[-1]:.2f}",
                  "offerCount": len(sellable(p.variants))}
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
    if info := INFO.get(route.rstrip("/")):
        return _render(f"{info[0]} | {settings.shop_name}", info[1].replace("{pay}", _pay()), canonical=_abs(route.rstrip("/")))
    return _render(f"Сторінку не знайдено | {settings.shop_name}", DESCRIPTION, noindex=True)


@root.get("/sitemap.xml")
async def sitemap(session: Session) -> Response:
    paths = ["/", "/catalog", *INFO]
    paths += [f"/catalog/{slug}" for slug in [c.slug for c in await visible_categories(session)]]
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
    if settings.demo:  # тестову версію в пошук не пропонуємо
        return "\n".join(lines + [""])
    return "\n".join(lines + ["", f"Sitemap: {_abs('/sitemap.xml')}", ""])


def valid_gtin(code: str | None) -> bool:
    """Штрихкод EAN/UPC з правильною контрольною цифрою (внутрішні коди магазину Google не приймає)."""
    if not code or not code.isdigit() or len(code) not in (8, 12, 13, 14):
        return False
    digits = [int(c) for c in code]
    body = digits[:-1][::-1]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(body))
    return (10 - total % 10) % 10 == digits[-1]


@root.get("/feed/google.xml")
async def google_feed(session: Session) -> Response:
    """Фід для Google Merchant Center: кожен варіант (колір) — окремий товар, згрупований за моделлю."""
    from xml.sax.saxutils import escape as x

    products = await session.scalars(
        select(Product)
        .where(Product.is_published.is_(True))
        .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category))
        .order_by(Product.id)
    )
    items = []
    for p in products:
        for v in p.variants:
            image = next((i for i in p.images if i.variant_id == v.id), p.images[0] if p.images else None)
            title = p.name + (f", {v}" if len(p.variants) > 1 and str(v) else "")
            fields = {
                "id": str(v.id),
                "item_group_id": str(p.id),
                "title": title[:150],
                "description": _cut(p.description, 5000) if p.description.strip() else title,
                "link": _abs(f"/product/{p.slug}?variant={v.id}"),
                "availability": "in_stock" if v.stock > 0 else "out_of_stock",
                "condition": "new",
            }
            if image:
                fields["image_link"] = _abs(image.url) if image.url.startswith("/") else image.url
            if v.old_price and v.old_price > v.price:
                fields["price"] = f"{v.old_price:.2f} UAH"
                fields["sale_price"] = f"{v.price:.2f} UAH"
            else:
                fields["price"] = f"{v.price:.2f} UAH"
            if p.brand:
                fields["brand"] = p.brand
            if valid_gtin(v.barcode):
                fields["gtin"] = v.barcode
            if v.sku:
                fields["mpn"] = v.sku
            if not (p.brand and (valid_gtin(v.barcode) or v.sku)):
                fields["identifier_exists"] = "no"
            if v.color:
                fields["color"] = v.color
            if p.category:
                fields["product_type"] = p.category.name
            items.append("<item>" + "".join(f"<g:{k}>{x(val)}</g:{k}>" for k, val in fields.items()) + "</item>")
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>'
        f"<title>{x(settings.shop_name)}</title><link>{x(_abs('/'))}</link>"
        f"<description>{x(DESCRIPTION)}</description>" + "".join(items) + "</channel></rss>\n"
    )
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})
