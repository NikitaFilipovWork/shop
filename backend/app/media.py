"""Фото товарів на нашому сервері: папка settings.media_dir, адреса на сайті /media/...

Фото з Vivat і завантажені вручну зберігаються однаково, як у великих магазинах:
- products/<id товару>/<випадкове ім'я>.webp — до 1600 px, для сторінки товару;
- thumbs/products/<id товару>/<те саме ім'я>.webp — 480 px, для карток каталогу (швидко на телефоні).
"""

import uuid
from io import BytesIO
from pathlib import Path
from typing import Annotated

from PIL import Image, ImageOps

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import delete, event, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import MediaFile, ProductImage, SpinFile

URL_PREFIX = "/media/"
THUMBS = "thumbs/"
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAIN_SIZE = 1600
THUMB_SIZE = 480
Image.MAX_IMAGE_PIXELS = 60_000_000  # захист від «бомб» — файлів, що розпаковуються в гігабайти


def image_ext(content: bytes) -> str | None:
    """Тип картинки за її вмістом (не за назвою файла)."""
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    return None


def _root() -> Path:
    return Path(settings.media_dir).resolve()


def _path(url: str) -> Path | None:
    """Файл для адреси /media/...; None — якщо адреса чужа або веде за межі папки."""
    if not url.startswith(URL_PREFIX):
        return None
    root = _root()
    path = (root / url.removeprefix(URL_PREFIX)).resolve()
    return path if path.is_relative_to(root) and path != root else None


def _webp(img: Image.Image, size: int) -> bytes:
    img = img.copy()
    img.thumbnail((size, size), Image.Resampling.LANCZOS)
    buf = BytesIO()
    img.save(buf, "WEBP", quality=82, method=5)
    return buf.getvalue()


def open_image(content: bytes) -> Image.Image:
    """Перевірене й розпаковане фото; ValueError — зрозуміла менеджеру причина відмови."""
    if image_ext(content) is None:
        raise ValueError("Це не фото (підходять JPG, PNG, WebP)")
    if len(content) > MAX_IMAGE_BYTES:
        raise ValueError("Фото завелике (більше 10 МБ)")
    try:
        img = Image.open(BytesIO(content))
        img.load()
    except Exception as e:  # Pillow на пошкоджених файлах кидає різне (OSError, SyntaxError, AttributeError…)
        raise ValueError("Це не фото або файл пошкоджено") from e
    return img


def save_file(rel: str, content: bytes) -> str:
    path = _root() / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return f"{URL_PREFIX}{rel}"


def save_image(product_id: int, content: bytes) -> str:
    img = ImageOps.exif_transpose(open_image(content))  # фото з телефона: повертаємо, як знято
    img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") and "transparency" in img.info or img.mode in ("RGBA", "LA") else "RGB")

    rel = f"products/{product_id}/{uuid.uuid4().hex}.webp"
    for prefix, size in (("", MAIN_SIZE), (THUMBS, THUMB_SIZE)):
        save_file(prefix + rel, _webp(img, size))
    return f"{URL_PREFIX}{rel}"


def thumb_url(url: str) -> str:
    """Адреса мініатюри для карток каталогу; для старих фото без мініатюри — саме фото."""
    if not url.startswith(URL_PREFIX) or url.startswith(URL_PREFIX + THUMBS):
        return url
    thumb = URL_PREFIX + THUMBS + url.removeprefix(URL_PREFIX)
    if settings.media_in_db and url.endswith(".webp"):
        return thumb  # файла на диску може ще не бути — serve() поверне його з бази
    path = _path(thumb)
    return thumb if path is not None and path.is_file() else url


def delete_image(url: str) -> None:
    for u in {url, thumb_url(url)}:
        path = _path(u)
        if path is not None and path.is_file():
            path.unlink()


def _keys(url: str) -> list[str]:
    """Шляхи фото й мініатюри в базі; чуже посилання — нічого."""
    if not url.startswith(URL_PREFIX) or _path(url) is None:
        return []
    rel = url.removeprefix(URL_PREFIX)
    return [rel, THUMBS + rel]


# Копія фото в базі пишеться й зникає в тій самій транзакції, що й запис про фото товару.
@event.listens_for(ProductImage, "after_insert")
@event.listens_for(ProductImage, "after_update")
@event.listens_for(SpinFile, "after_insert")
def _store(_mapper, connection, image: ProductImage | SpinFile) -> None:
    if not settings.media_in_db:
        return
    for key in _keys(image.url):
        path = _path(URL_PREFIX + key)
        if path.is_file():
            connection.execute(delete(MediaFile).where(MediaFile.path == key))
            connection.execute(insert(MediaFile).values(path=key, content=path.read_bytes()))


@event.listens_for(ProductImage, "after_delete")
@event.listens_for(SpinFile, "after_delete")
def _forget(_mapper, connection, image: ProductImage | SpinFile) -> None:
    if settings.media_in_db and (keys := _keys(image.url)):
        connection.execute(delete(MediaFile).where(MediaFile.path.in_(keys)))


async def _restore(session: AsyncSession, path: Path) -> bool:
    """Повернути файл із бази на диск (хостинг стер його, поки сайт спав)."""
    stored = await session.get(MediaFile, path.relative_to(_root()).as_posix())
    if stored is None:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")  # сусідній запит не побачить пів файла
    tmp.write_bytes(stored.content)
    tmp.replace(path)
    return True


router = APIRouter()


@router.get("/media/{name:path}", include_in_schema=False)
async def serve(name: str, session: Annotated[AsyncSession, Depends(get_session)]) -> FileResponse:
    path = _path(URL_PREFIX + name)
    if path is None or not (path.is_file() or settings.media_in_db and await _restore(session, path)):
        raise HTTPException(404)
    kind = "model/gltf-binary" if path.suffix == ".glb" else None  # решту типів Python знає сам
    return FileResponse(path, media_type=kind, headers={"Cache-Control": "public, max-age=31536000, immutable"})


async def optimize_existing(session) -> int:
    """Фото, збережені до появи мініатюр: стискаємо у WebP, робимо мініатюру, оновлюємо адресу.
    Запуск один раз після оновлення: python -m app.media"""
    from sqlalchemy import select

    done = 0
    for image in list(await session.scalars(select(ProductImage))):
        path = _path(image.url)
        if path is None or not path.is_file() or thumb_url(image.url) != image.url:
            continue  # чуже посилання, файла немає або вже оброблено
        try:
            new_url = save_image(image.product_id, path.read_bytes())
        except ValueError:
            continue
        image.url = new_url
        await session.commit()
        path.unlink()
        done += 1
    return done


if __name__ == "__main__":
    import asyncio

    from app.db import SessionLocal

    async def _main() -> None:
        async with SessionLocal() as session:
            print(f"Оброблено фото: {await optimize_existing(session)}")

    asyncio.run(_main())
