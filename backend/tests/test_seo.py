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
    await make_product("Видимий", slug="v", category=await make_category("Рюкзаки", "riukzaky"))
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


async def test_google_merchant_feed(client, session, make_category, make_product):
    """Фід для Google Merchant Center (безкоштовні оголошення в Google Покупках)."""
    import xml.etree.ElementTree as ET

    cat = await make_category("Рюкзаки", "riukzaky")
    p = await make_product(
        "Рюкзак Kite",
        slug="kite",
        category=cat,
        brand="Kite",
        description="Легкий & зручний",
        variants=[
            {"sku": "K-1", "barcode": "4820000000017", "color": "Синій", "price": D("2399"), "old_price": D("2899"), "stock": 3},
            {"sku": "K-2", "barcode": "123", "color": "Чорний", "price": D("2399"), "stock": 0},
        ],
    )
    session.add(ProductImage(product_id=p.id, url="/media/products/1/a.webp"))
    await make_product("Прихований", slug="h", is_published=False)
    await session.commit()

    r = await client.get("/feed/google.xml")

    assert r.status_code == 200
    g = "{http://base.google.com/ns/1.0}"
    items = ET.fromstring(r.content).findall("./channel/item")
    assert len(items) == 2
    blue, black = items
    assert blue.findtext(f"{g}id") == str(p.variants[0].id)
    assert blue.findtext(f"{g}item_group_id") == str(p.id)
    assert blue.findtext(f"{g}title") == "Рюкзак Kite, Синій"
    assert blue.findtext(f"{g}description") == "Легкий & зручний"
    assert blue.findtext(f"{g}link") == f"https://shop.example.ua/product/kite?variant={p.variants[0].id}"
    assert blue.findtext(f"{g}image_link") == "https://shop.example.ua/media/products/1/a.webp"
    assert blue.findtext(f"{g}price") == "2899.00 UAH"
    assert blue.findtext(f"{g}sale_price") == "2399.00 UAH"
    assert blue.findtext(f"{g}availability") == "in_stock"
    assert blue.findtext(f"{g}condition") == "new"
    assert blue.findtext(f"{g}brand") == "Kite"
    assert blue.findtext(f"{g}gtin") == "4820000000017"
    assert blue.findtext(f"{g}mpn") == "K-1"
    assert blue.findtext(f"{g}color") == "Синій"
    assert black.findtext(f"{g}availability") == "out_of_stock"
    assert black.findtext(f"{g}price") == "2399.00 UAH"
    assert black.find(f"{g}sale_price") is None
    assert black.find(f"{g}gtin") is None  # «123» — не справжній штрихкод


async def seo_head(client, path):
    return (await client.get("/api/seo/head", params={"path": path})).text


async def test_info_pages_have_own_titles(client):
    titles = set()
    for path in ("/delivery", "/returns", "/contacts", "/offer", "/privacy"):
        text = await seo_head(client, path)
        assert f'<link rel="canonical" href="https://shop.example.ua{path}">' in text, path
        assert "noindex" not in text
        titles.add(text.split("</title>")[0])
    assert len(titles) == 5


async def test_unknown_page_is_not_indexed(client):
    assert "noindex" in await seo_head(client, "/nema-takoi-storinky")


@pytest.mark.parametrize("online", [True, False])
async def test_descriptions_promise_only_real_payment(client, session, make_product, monkeypatch, online):
    monkeypatch.setattr(settings, "payment_provider", "liqpay")
    monkeypatch.setattr(settings, "liqpay_public_key", "p" if online else "")
    monkeypatch.setattr(settings, "liqpay_private_key", "k" if online else "")
    monkeypatch.setattr(settings, "cash_on_delivery", True)
    await make_product("Термос", slug="termos")
    for path in ("/product/termos", "/delivery"):
        html = await head(client, path)
        assert ("карткою" in html) is online, path
        assert "при отриманні" in html, path


def test_shop_name_is_the_same_everywhere():
    """Назву міняємо в кількох файлах — жоден не має відстати."""
    from pathlib import Path

    from app.config import Settings

    root = Path(__file__).parents[2]
    name = Settings.model_fields["shop_name"].default
    assert name == "store"
    for file, text in {
        "frontend/src/config.ts": f"name: '{name}'",
        "frontend/index.html": f"<title>{name} — ",
        "docker-compose.prod.yml": f"${{SHOP_NAME:-{name}}}",
        "deploy/env.prod.example": f"SHOP_NAME={name}\n",
    }.items():
        assert text in (root / file).read_text(encoding="utf-8"), file
