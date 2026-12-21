"""Фото товарів на нашому сервері: папка settings.media_dir, адреса на сайті /media/...

Фото з Vivat і завантажені вручну зберігаються однаково: products/<id товару>/<випадкове ім'я>.jpg
"""

import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.config import settings

URL_PREFIX = "/media/"
MAX_IMAGE_BYTES = 10 * 1024 * 1024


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


def save_image(product_id: int, content: bytes) -> str:
    ext = image_ext(content)
    if ext is None:
        raise ValueError("Це не фото (підходять JPG, PNG, WebP)")
    if len(content) > MAX_IMAGE_BYTES:
        raise ValueError("Фото завелике (більше 10 МБ)")
    folder = _root() / "products" / str(product_id)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (folder / name).write_bytes(content)
    return f"{URL_PREFIX}products/{product_id}/{name}"


def delete_image(url: str) -> None:
    path = _path(url)
    if path is not None and path.is_file():
        path.unlink()


router = APIRouter()


@router.get("/media/{name:path}", include_in_schema=False)
async def serve(name: str) -> FileResponse:
    path = _path(URL_PREFIX + name)
    if path is None or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, headers={"Cache-Control": "public, max-age=604800"})
