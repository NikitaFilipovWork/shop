"""Фото товарів зберігаються на нашому сервері в папці media і віддаються за адресою /media/..."""

from pathlib import Path

import pytest

from app import media
from app.config import settings

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"0" * 100


@pytest.mark.parametrize(("content", "ext"), [(JPEG, ".jpg"), (PNG, ".png"), (WEBP, ".webp"), (b"<html>", None)])
def test_image_ext_by_content(content, ext):
    assert media.image_ext(content) == ext


def test_save_and_delete_image():
    url = media.save_image(7, JPEG)

    assert url.startswith("/media/products/7/") and url.endswith(".jpg")
    path = Path(settings.media_dir) / url.removeprefix("/media/")
    assert path.read_bytes() == JPEG

    media.delete_image(url)
    assert not path.exists()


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
    url = media.save_image(3, PNG)

    r = await client.get(url)

    assert r.status_code == 200
    assert r.content == PNG
