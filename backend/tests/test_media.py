"""Фото товарів зберігаються на нашому сервері в папці media і віддаються за адресою /media/..."""

from pathlib import Path

import pytest

from app import media
from app.config import settings
from tests import images as real

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"0" * 100


@pytest.mark.parametrize(("content", "ext"), [(JPEG, ".jpg"), (PNG, ".png"), (WEBP, ".webp"), (b"<html>", None)])
def test_image_ext_by_content(content, ext):
    assert media.image_ext(content) == ext


def test_save_and_delete_image():
    url = media.save_image(7, real.JPEG)

    assert url.startswith("/media/products/7/") and url.endswith(".webp")
    path = Path(settings.media_dir) / url.removeprefix("/media/")
    thumb = Path(settings.media_dir) / media.thumb_url(url).removeprefix("/media/")
    assert path.read_bytes()[8:12] == b"WEBP"
    assert thumb.exists() and thumb != path

    media.delete_image(url)
    assert not path.exists() and not thumb.exists()


def test_big_photo_is_shrunk_and_thumb_made():
    """Фото з телефона на 4000 px: на сайті — до 1600 px, у картці каталогу — 480 px."""
    from io import BytesIO

    from PIL import Image

    url = media.save_image(7, real.image_bytes("JPEG", size=(4000, 3000)))

    main = Image.open(Path(settings.media_dir) / url.removeprefix("/media/"))
    thumb = Image.open(Path(settings.media_dir) / media.thumb_url(url).removeprefix("/media/"))
    assert max(main.size) == 1600 and main.size[0] > main.size[1]
    assert max(thumb.size) == 480
    assert BytesIO  # noqa


def test_transparent_png_keeps_transparency():
    from PIL import Image

    url = media.save_image(7, real.image_bytes("PNG", mode="RGBA", color=(0, 0, 0, 0)))
    img = Image.open(Path(settings.media_dir) / url.removeprefix("/media/"))
    assert img.mode == "RGBA"


def test_broken_file_with_photo_header_rejected():
    with pytest.raises(ValueError, match="Це не фото"):
        media.save_image(7, b"\xff\xd8\xff\xe0 broken")


def test_thumb_url_for_old_photos_falls_back_to_original():
    """Фото, збережені до появи мініатюр, показуємо як є."""
    assert media.thumb_url("/media/products/7/old.jpg") == "/media/products/7/old.jpg"
    assert media.thumb_url("https://example.com/a.jpg") == "https://example.com/a.jpg"


def test_save_rejects_not_image():
    with pytest.raises(ValueError):
        media.save_image(7, b"<html>not a photo</html>")


def test_delete_ignores_foreign_urls(tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_text("x")

    media.delete_image("https://example.com/a.jpg")  # чуже посилання — нічого не робимо
    media.delete_image("/media/../secret.txt")  # спроба вийти з папки media

    assert outside.exists()


async def test_media_served_by_app(client):
    url = media.save_image(3, real.PNG)

    r = await client.get(url)

    assert r.status_code == 200
    assert r.headers["content-type"] == "image/webp"
    assert r.content == (Path(settings.media_dir) / url.removeprefix("/media/")).read_bytes()
    assert "immutable" in r.headers["cache-control"]  # ім'я файла випадкове й не змінюється


async def test_catalog_cards_use_thumbnails(client, session, make_product):
    from app.models import ProductImage

    product = await make_product("Термос", slug="t")
    url = media.save_image(product.id, real.JPEG)
    session.add(ProductImage(product_id=product.id, url=url))
    await session.commit()

    card = (await client.get("/api/products")).json()["items"][0]
    detail = (await client.get("/api/products/t")).json()

    assert card["image"] == media.thumb_url(url) != url  # у каталозі — легка мініатюра
    assert detail["images"][0]["url"] == url  # на сторінці товару — велике фото
    assert detail["images"][0]["thumb"] == media.thumb_url(url)  # для мініатюр галереї


async def test_optimize_old_photos(session, make_product):
    """Команда для старих фото (до мініатюр): велике JPG → WebP + мініатюра, адреса в базі оновлюється."""
    from sqlalchemy import select

    from app.models import ProductImage

    product = await make_product("Термос", slug="t")
    folder = Path(settings.media_dir) / "products" / str(product.id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "old.jpg").write_bytes(real.image_bytes("JPEG", size=(3000, 2000)))
    session.add(ProductImage(product_id=product.id, url=f"/media/products/{product.id}/old.jpg"))
    session.add(ProductImage(product_id=product.id, url="https://example.com/foreign.jpg"))
    await session.commit()

    done = await media.optimize_existing(session)

    session.expire_all()
    local, foreign = sorted((i.url for i in await session.scalars(select(ProductImage))), key=lambda u: u.startswith("http"))
    assert done == 1
    assert foreign == "https://example.com/foreign.jpg"
    assert local.endswith(".webp") and media.thumb_url(local) != local
    assert not (folder / "old.jpg").exists()
    assert await media.optimize_existing(session) == 0  # вдруге нічого не робить
