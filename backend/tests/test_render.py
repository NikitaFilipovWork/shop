"""Тестова версія на безкоштовному Render: фото в базі, сайт закрито від Google, адреса бази з Render."""

import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app import media
from app.config import Settings, production_problems, settings
from app.models import MediaFile, ProductImage
from tests import images as real

ROOT = Path(__file__).parents[2]


@pytest.fixture
def in_db(monkeypatch):
    monkeypatch.setattr(settings, "media_in_db", True)


async def _photo(session, product) -> ProductImage:
    image = ProductImage(product_id=product.id, url=media.save_image(product.id, real.JPEG))
    session.add(image)
    await session.commit()
    return image


async def test_photo_survives_lost_disk(client, session, make_product, media_dir, in_db):
    """Render стирає файли, коли сайт засинає: фото й мініатюра повертаються з бази."""
    image = await _photo(session, await make_product())
    thumb = media.thumb_url(image.url)
    before = {u: (await client.get(u)).content for u in (image.url, thumb)}
    shutil.rmtree(media_dir)

    assert media.thumb_url(image.url) == thumb != image.url  # каталог і далі бере легку мініатюру
    for url, content in before.items():
        r = await client.get(url)
        assert r.status_code == 200 and r.content == content
        assert r.headers["content-type"] == "image/webp"
    assert (media_dir / image.url.removeprefix("/media/")).is_file()  # далі — вже з диска


async def test_deleted_photo_leaves_database(client, session, make_product, in_db):
    image = await _photo(session, await make_product())
    assert await session.scalar(select(func.count()).select_from(MediaFile)) == 2
    url = image.url
    await session.delete(image)
    await session.commit()
    media.delete_image(url)

    assert await session.scalar(select(func.count()).select_from(MediaFile)) == 0
    assert (await client.get(url)).status_code == 404


async def test_own_server_keeps_photos_only_on_disk(session, make_product):
    await _photo(session, await make_product())
    assert await session.scalar(select(func.count()).select_from(MediaFile)) == 0


async def test_foreign_photo_link_is_not_stored(session, make_product, in_db):
    product = await make_product()
    session.add(ProductImage(product_id=product.id, url="https://example.com/a.jpg"))
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(MediaFile)) == 0


async def test_demo_is_hidden_from_search(client, monkeypatch):
    monkeypatch.setattr(settings, "demo", True)
    for path in ("/", "/catalog", "/delivery"):
        r = await client.get("/api/seo/head", params={"path": path})
        assert '<meta name="robots" content="noindex">' in r.text, path
    assert "Sitemap" not in (await client.get("/robots.txt")).text


@pytest.mark.parametrize(
    ("given", "used"),
    [
        ("postgresql://u:p@db/shop", "postgresql+asyncpg://u:p@db/shop"),
        ("postgres://u:p@db/shop", "postgresql+asyncpg://u:p@db/shop"),
        ("postgresql://u:p@db/shop?sslmode=require&channel_binding=require", "postgresql+asyncpg://u:p@db/shop?ssl=require"),
        ("postgresql+asyncpg://u:p@db/shop", "postgresql+asyncpg://u:p@db/shop"),
        ("sqlite+aiosqlite://", "sqlite+aiosqlite://"),
    ],
)
def test_database_url_as_hosting_gives_it(given, used):
    assert Settings(database_url=given).database_url == used


def test_render_updates_only_after_green_checks():
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "autoDeployTrigger: checksPass" in text
    assert text.count("plan: free") == 2  # сайт і база: нічого платного
    assert "region: frankfurt" in text
    password = text.split("key: ADMIN_PASSWORD")[1].split("- key")[0]
    assert "sync: false" in password and "value:" not in password


SANDBOX = {
    "environment": "production", "secret_key": "x" * 40, "admin_password": "Very-Long-Pass-123",
    "site_url": "https://demo.example.ua", "api_url": "https://demo.example.ua", "payment_provider": "liqpay",
    "liqpay_public_key": "sandbox_i1", "liqpay_private_key": "sandbox_k1", "liqpay_sandbox": True,
}


def test_demo_accepts_test_payments():
    assert production_problems(Settings(**SANDBOX, demo=True)) == []


@pytest.mark.parametrize(
    "override",
    [
        {"liqpay_private_key": "live_key", "liqpay_public_key": "i1"},
        {"liqpay_sandbox": False},
        {"payment_provider": "mono", "mono_token": "token"},
    ],
)
def test_demo_never_takes_real_money(override):
    assert production_problems(Settings(**(SANDBOX | override), demo=True))


def test_real_shop_refuses_test_keys():
    """Перенесли тестові ключі на справжній сайт: покупець «заплатив» би, а грошей немає."""
    assert production_problems(Settings(**(SANDBOX | {"liqpay_sandbox": False})))


def test_render_uses_liqpay_test_mode_without_keys_in_file():
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "key: PAYMENT_PROVIDER\n        value: liqpay" in text
    assert 'key: LIQPAY_SANDBOX\n        value: "true"' in text
    for key in ("LIQPAY_PUBLIC_KEY", "LIQPAY_PRIVATE_KEY"):
        block = text.split(f"key: {key}")[1].split("- key")[0]
        assert "sync: false" in block and "value:" not in block
