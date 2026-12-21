"""SEO: пошуковики й месенджери бачать назву, опис, фото й ціну кожного товару.

Сайт — React (SPA), тож nginx вставляє в index.html «голову» сторінки від бекенду (/api/seo/head).
Плюс sitemap.xml і robots.txt.
"""

import json
import re
from decimal import Decimal

import pytest

from app.config import settings
from app.models import ProductImage

D = Decimal


@pytest.fixture(autouse=True)
def site(monkeypatch):
    monkeypatch.setattr(settings, "site_url", "https://shop.example.ua")
    monkeypatch.setattr(settings, "shop_name", "Ранець")


def json_ld(html: str) -> dict:
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    assert m, html
    return json.loads(m.group(1))


async def head(client, path: str) -> str:
    r = await client.get("/api/seo/head", params={"path": path})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    return r.text


async def test_product_head(client, session, make_category, make_product):
    cat = await make_category("Термоси", "termosy")
    p = await make_product(
        "Термос 350 мл <Kite>",
        slug="termos-350",
        category=cat,
        brand="Kite",
        description="Тримає тепло 12 годин.",
        variants=[{"sku": "T-1", "price": D("599"), "old_price": D("699"), "stock": 3}],
    )
    session.add(ProductImage(product_id=p.id, url="/media/products/1/a.webp"))
    await session.commit()

    html = await head(client, "/product/termos-350")

    assert "<title>Термос 350 мл &lt;Kite&gt; — купити за 599 грн | Ранець</title>" in html
    assert '<meta name="description" content="Тримає тепло 12 годин.' in html
    assert '<link rel="canonical" href="https://shop.example.ua/product/termos-350">' in html
    assert '<meta property="og:image" content="https://shop.example.ua/media/products/1/a.webp">' in html
    assert '<meta property="og:type" content="product">' in html
    assert "noindex" not in html
    data = json_ld(html)
    assert data["@type"] == "Product"
    assert data["name"] == "Термос 350 мл <Kite>"
    assert data["brand"] == {"@type": "Brand", "name": "Kite"}
    assert data["sku"] == "T-1"
    assert data["image"] == ["https://shop.example.ua/media/products/1/a.webp"]
    assert data["offers"]["price"] == "599.00"
    assert data["offers"]["priceCurrency"] == "UAH"
    assert data["offers"]["availability"] == "https://schema.org/InStock"
    assert "<script" not in html.split("application/ld+json")[1].split("</script>")[0]  # без ін'єкцій


async def test_product_without_description_gets_generated_one(client, make_product):
    await make_product("Пенал", slug="penal", variants=[{"price": D("250"), "stock": 0}])

    html = await head(client, "/product/penal")

    assert "Пенал за 250 грн" in html
    assert json_ld(html)["offers"]["availability"] == "https://schema.org/OutOfStock"


async def test_variants_price_range(client, make_product):
    await make_product("Рюкзак", slug="r", variants=[{"price": D("1200"), "stock": 1}, {"price": D("1500"), "stock": 1}])

    data = json_ld(await head(client, "/product/r"))

    assert data["offers"]["@type"] == "AggregateOffer"
    assert (data["offers"]["lowPrice"], data["offers"]["highPrice"]) == ("1200.00", "1500.00")


async def test_hidden_or_missing_product_noindex(client, make_product):
    await make_product("Прихований", slug="h", is_published=False)

    for path in ("/product/h", "/product/nope"):
        html = await head(client, path)
        assert '<meta name="robots" content="noindex">' in html
        assert "Прихований" not in html


async def test_category_head(client, make_category):
    await make_category("Рюкзаки", "riukzaky")

    html = await head(client, "/catalog/riukzaky")

    assert "<title>Рюкзаки — купити в інтернет-магазині | Ранець</title>" in html
    assert '<link rel="canonical" href="https://shop.example.ua/catalog/riukzaky">' in html


@pytest.mark.parametrize("path", ["/cart", "/checkout", "/order/abc", "/orders", "/catalog?q=x"])
async def test_private_pages_noindex(client, path):
    assert '<meta name="robots" content="noindex">' in await head(client, path)


async def test_home_head(client):
    html = await head(client, "/")
    assert "<title>Ранець — рюкзаки, пенали, пляшки й термоси</title>" in html
    assert '<link rel="canonical" href="https://shop.example.ua/">' in html


async def test_sitemap(client, make_category, make_product):
    await make_category("Рюкзаки", "riukzaky")
    await make_product("Видимий", slug="v")
    await make_product("Прихований", slug="h", is_published=False)

    r = await client.get("/sitemap.xml")

    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    assert "<loc>https://shop.example.ua/</loc>" in r.text
    assert "<loc>https://shop.example.ua/product/v</loc>" in r.text
    assert "<loc>https://shop.example.ua/catalog/riukzaky</loc>" in r.text
    assert "/product/h<" not in r.text


async def test_robots(client):
    r = await client.get("/robots.txt")

    assert r.status_code == 200
    assert "Disallow: /admin" in r.text
    assert "Disallow: /checkout" in r.text
    assert "Sitemap: https://shop.example.ua/sitemap.xml" in r.text


async def test_query_flag_from_nginx(client, make_category):
    """nginx передає шлях окремо, а наявність параметрів — прапорцем q=1."""
    await make_category("Рюкзаки", "riukzaky")
    r = await client.get("/api/seo/head", params={"path": "/catalog/riukzaky", "q": "1"})
    assert '<meta name="robots" content="noindex">' in r.text
