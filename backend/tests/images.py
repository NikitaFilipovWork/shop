"""Справжні маленькі картинки для тестів (магазин тепер розбирає й стискає фото)."""

from io import BytesIO

from PIL import Image


def image_bytes(fmt: str = "JPEG", size=(40, 30), color=(200, 30, 30), mode="RGB") -> bytes:
    buf = BytesIO()
    Image.new(mode, size, color).save(buf, fmt)
    return buf.getvalue()


JPEG = image_bytes("JPEG")
PNG = image_bytes("PNG", color=(10, 120, 200))
