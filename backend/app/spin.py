"""Товар, який можна крутити: кадри 360° по колу або 3D-модель GLB.

Кадри менеджер знімає на поворотному столику (docs/360.md), модель — готовий файл.
Обидва завантажуються на сторінці товару в адмінці й лежать поруч із фото, у /media/products/<id>/.
"""

import json
import re
import struct
import uuid
from io import BytesIO

from PIL import Image, ImageOps
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData, UploadFile

from app import media
from app.config import settings
from app.models import Product, SpinFile

FRAME_SIZE = 1200
READY_BYTES = 500 * 1024  # кадр, уже стиснутий у браузері менеджера, зберігаємо без перетискання
MIN_FRAMES, MAX_FRAMES = 12, 72
MB = 1024 * 1024
ACTIONS = {"spin_upload", "spin_reverse", "spin_delete", "model_upload", "model_delete"}


def max_model_bytes() -> int:
    """У безкоштовній базі місця мало, а файл щоразу читається в пам'ять цілком."""
    return (8 if settings.media_in_db else 15) * MB


def prepare_frame(content: bytes) -> tuple[bytes, str, tuple[int, int]]:
    """Кадр для сайту: вміст, розширення, розмір."""
    img = media.open_image(content)
    ext = media.image_ext(content)
    ready = max(img.size) <= FRAME_SIZE and len(content) <= READY_BYTES and ext != ".png"
    if ready and not {"exif", "xmp"} & img.info.keys():
        return content, ext, img.size
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((FRAME_SIZE, FRAME_SIZE), Image.Resampling.LANCZOS)
    buf = BytesIO()
    img.save(buf, "WEBP", quality=80, method=2, exif=b"", xmp=b"")
    return buf.getvalue(), ".webp", img.size


def _json_chunk(content: bytes) -> dict:
    if len(content) < 20 or content[:4] != b"glTF" or struct.unpack_from("<I", content, 4)[0] != 2:
        raise ValueError("Це не файл GLB")
    broken = ValueError("Файл GLB пошкоджено")
    total, size, kind = struct.unpack_from("<III", content, 8)
    if total != len(content) or kind != 0x4E4F534A or 20 + size > total:
        raise broken
    try:
        doc = json.loads(content[20 : 20 + size])
    except ValueError as e:
        raise broken from e
    lists = ("meshes", "images", "buffers", "extensionsRequired")
    if not isinstance(doc, dict) or not all(isinstance(doc.get(k, []), list) for k in lists):
        raise broken
    return doc


def check_glb(content: bytes) -> None:
    """Модель має відкритися в покупця: один файл, без зовнішніх посилань і стиснення, яке сайт не розпакує."""
    if len(content) > max_model_bytes():
        raise ValueError(f"Модель більша за {max_model_bytes() // MB} МБ — зменшіть її перед завантаженням")
    doc = _json_chunk(content)
    if not doc.get("meshes"):
        raise ValueError("У файлі немає жодного предмета")
    if any("uri" in part for key in ("images", "buffers") for part in doc.get(key, []) if isinstance(part, dict)):
        raise ValueError("Модель має бути одним файлом GLB, разом із текстурами")
    packed = ("KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_meshopt_compression", "KHR_texture_basisu")
    if set(packed) & {str(e) for e in doc.get("extensionsRequired", [])}:
        raise ValueError("Збережіть модель без стиснення (Draco, Meshopt, KTX2) і завантажте ще раз")


def _by_name(upload: UploadFile) -> list:
    """IMG_2 раніше за IMG_10."""
    return [(int(p), "") if p.isdecimal() else (0, p) for p in re.split(r"(\d+)", (upload.filename or "").casefold())]


def _uploads(form: FormData, field: str) -> list[UploadFile]:
    return [f for f in form.getlist(field) if isinstance(f, UploadFile) and f.filename]


async def _frames(form: FormData) -> list[tuple[bytes, str]]:
    uploads = sorted(_uploads(form, "frames"), key=_by_name)
    if not uploads:
        raise ValueError("Оберіть кадри")
    if len(uploads) < MIN_FRAMES:
        raise ValueError(f"Кадрів {len(uploads)}, а потрібно щонайменше {MIN_FRAMES} (найкраще 24–36)")
    if len(uploads) > MAX_FRAMES:
        raise ValueError(f"Кадрів {len(uploads)}, а можна не більше {MAX_FRAMES}")
    result = []
    shape: tuple[int, int] | None = None
    for upload in uploads:
        content = await upload.read(media.MAX_IMAGE_BYTES + 1)
        try:
            ready, ext, size = await run_in_threadpool(prepare_frame, content)
        except ValueError as e:
            raise ValueError(f"«{upload.filename}»: {e}") from e
        shape = shape or size
        if size != shape:
            raise ValueError(f"«{upload.filename}»: усі кадри мають бути однакового розміру")
        result.append((ready, ext))
    return result


def _save(product_id: int, kind: str, files: list[tuple[bytes, str]]) -> list[SpinFile]:
    return [
        SpinFile(kind=kind, sort_order=n, url=media.save_file(f"products/{product_id}/{uuid.uuid4().hex}{ext}", content))
        for n, (content, ext) in enumerate(files)
    ]


async def change(form: FormData, session: AsyncSession, product: Product) -> tuple[str, list[str]]:
    """Дія зі сторінки товару. Повертає повідомлення й помилки; після помилки все лишається, як було."""
    action = str(form.get("action"))
    kind = "frame" if action.startswith("spin_") else "model"
    old = [f for f in product.spin_files if f.kind == kind]
    if action == "spin_reverse":
        for order, file in enumerate([*old[:1], *old[:0:-1]]):  # перший кадр — вигляд спереду — лишається першим
            file.sort_order = order
        await session.commit()
        return "Тепер крутиться в інший бік", []

    new: list[SpinFile] = []
    done = "Видалено"
    try:
        if action == "spin_upload":
            new = _save(product.id, kind, await _frames(form))
            done = f"Кадрів збережено: {len(new)}"
        elif action == "model_upload":
            uploads = _uploads(form, "model")
            if not uploads:
                raise ValueError("Оберіть файл GLB")
            content = await uploads[0].read(max_model_bytes() + 1)
            check_glb(content)
            new = _save(product.id, kind, [(content, ".glb")])
            done = "3D-модель збережено"
    except ValueError as e:
        return "", [str(e)]
    for file in old:
        product.spin_files.remove(file)
    product.spin_files.extend(new)
    await session.commit()
    for file in old:  # лише після вдалого збереження
        media.delete_image(file.url)
    return done, []
