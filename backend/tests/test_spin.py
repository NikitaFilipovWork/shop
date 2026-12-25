"""Товар, який можна крутити: кадри по колу або файл 3D-моделі GLB. Завантажує менеджер на сторінці товару."""

import json
import shutil
import struct
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import func, select

from app import spin
from app.config import settings
from app.models import MediaFile, Product, SpinFile
from tests import images as real
from tests.test_admin import admin_client, login  # noqa: F401


@pytest.fixture
async def manager(admin_client):
    await login(admin_client)
    return admin_client


def glb(doc: dict | None = None, version=2, extra=b"") -> bytes:
    doc = {"asset": {"version": "2.0"}, "meshes": [{"primitives": []}], "nodes": [{"mesh": 0}]} if doc is None else doc
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    chunk = struct.pack("<II", len(text), 0x4E4F534A) + text
    return struct.pack("<4sII", b"glTF", version, 12 + len(chunk)) + chunk + extra


def frame(shade: int, size=(60, 60)) -> bytes:
    return real.image_bytes("JPEG", size=size, color=(shade, shade, shade))


def frames(n: int, **kw):
    return [("frames", (f"IMG_{i}.jpg", frame(i * 6, **kw), "image/jpeg")) for i in range(1, n + 1)]


async def urls(session, pid, kind="frame") -> list[str]:
    q = select(SpinFile.url).where(SpinFile.product_id == pid, SpinFile.kind == kind).order_by(SpinFile.sort_order)
    return list(await session.scalars(q))


def shade(url: str) -> int:
    img = Image.open(Path(settings.media_dir) / url.removeprefix("/media/")).convert("L")
    return round(img.getpixel((30, 30)) / 6)


async def send(manager, pid, action, files=None):
    return await manager.post(f"/admin/products/{pid}", data={"action": action}, files=files, follow_redirects=True)


async def test_frames_go_in_order_of_names(manager, client, session, make_product):
    """Телефон чи комп'ютер віддає файли як завгодно: IMG_10 не має стати перед IMG_2."""
    p = await make_product("Рюкзак", slug="r")
    pid = p.id
    files = frames(24)
    r = await send(manager, pid, "spin_upload", sorted(files, key=lambda f: f[1][0]))
    assert "Кадрів збережено: 24" in r.text
    saved = await urls(session, pid)
    assert [shade(u) for u in saved] == list(range(1, 25))

    product = (await client.get("/api/products/r")).json()
    assert product["spin"] == saved and product["model"] is None
    assert (await client.get(saved[0])).status_code == 200
    assert all(u in r.text for u in saved)  # менеджер може подивитися


async def test_new_frames_replace_old_and_files_disappear(manager, session, make_product):
    pid = (await make_product("Рюкзак", slug="r")).id
    await send(manager, pid, "spin_upload", frames(12))
    old = await urls(session, pid)
    await send(manager, pid, "spin_upload", frames(24))
    assert len(await urls(session, pid)) == 24
    assert not any((Path(settings.media_dir) / u.removeprefix("/media/")).exists() for u in old)


async def test_frames_reverse_and_delete(manager, client, session, make_product):
    pid = (await make_product("Рюкзак", slug="r")).id
    await send(manager, pid, "spin_upload", frames(12))
    before = await urls(session, pid)
    await send(manager, pid, "spin_reverse")
    # Перший кадр — вигляд спереду — лишається першим.
    assert await urls(session, pid) == [before[0], *before[:0:-1]]
    await send(manager, pid, "spin_delete")
    assert (await client.get("/api/products/r")).json()["spin"] == []
    assert not any((Path(settings.media_dir) / u.removeprefix("/media/")).exists() for u in before)


@pytest.mark.parametrize(
    ("files", "message"),
    [
        (frames(5), "щонайменше 12"),
        (frames(73), "не більше 72"),
        ([*frames(12), ("frames", ("b.jpg", b"hello", "image/jpeg"))], "Це не фото"),
        ([*frames(12), ("frames", ("b.jpg", frame(1, size=(60, 90)), "image/jpeg"))], "однакового розміру"),
        (None, "Оберіть кадри"),
    ],
)
async def test_bad_frames_change_nothing(manager, session, make_product, media_dir, files, message):
    pid = (await make_product("Рюкзак", slug="r")).id
    await send(manager, pid, "spin_upload", frames(12))
    before = await urls(session, pid)
    r = await send(manager, pid, "spin_upload", files)
    assert message in r.text
    assert await urls(session, pid) == before
    assert len([f for f in media_dir.rglob("*") if f.is_file()]) == 12  # від невдалої спроби сміття немає


def test_ready_frame_is_kept_as_is_and_big_one_is_shrunk():
    """Кадри вже стиснуті в браузері менеджера: перестискати 36 штук на слабкому сервері — хвилини."""
    ready = frame(9)
    assert spin.prepare_frame(ready)[0] == ready
    content, ext, size = spin.prepare_frame(real.image_bytes("JPEG", size=(4000, 3000)))
    assert ext == ".webp" and Image.open(BytesIO(content)).size == size == (1200, 900)


def test_phone_frame_loses_place_and_rotation():
    """У фото з телефона записано місце зйомки — на сайт воно потрапити не має."""
    exif = Image.Exif()
    exif[0x0112] = 6  # повернуто
    exif[0x010F] = "Phone"
    buf = BytesIO()
    Image.new("RGB", (60, 40)).save(buf, "JPEG", exif=exif)
    content, _ext, size = spin.prepare_frame(buf.getvalue())
    assert size == (40, 60) and not Image.open(BytesIO(content)).getexif()


async def test_model_upload_and_delete(manager, client, session, make_product):
    pid = (await make_product("Рюкзак", slug="r")).id
    r = await send(manager, pid, "model_upload", [("model", ("r.glb", glb(), "application/octet-stream"))])
    assert "3D-модель збережено" in r.text
    [url] = await urls(session, pid, "model")
    assert (await client.get("/api/products/r")).json()["model"] == url and url in r.text
    got = await client.get(url)
    assert got.content == glb() and got.headers["content-type"] == "model/gltf-binary"

    await send(manager, pid, "model_delete")
    assert (await client.get("/api/products/r")).json()["model"] is None
    assert (await client.get(url)).status_code == 404


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"hello", "Це не файл GLB"),
        (b"", "Це не файл GLB"),
        (glb(version=1), "Це не файл GLB"),
        (glb(extra=b"1234"), "пошкоджено"),
        (glb()[:-4], "пошкоджено"),
        (glb({"asset": {}, "meshes": []}), "немає жодного предмета"),
        (glb({"asset": {}, "meshes": 5}), "пошкоджено"),
        (glb({"meshes": [{}], "images": [{"uri": "https://example.com/a.png"}]}), "одним файлом"),
        (glb({"meshes": [{}], "buffers": [{"uri": "a.bin"}]}), "одним файлом"),
        (glb({"meshes": [{}], "extensionsRequired": ["KHR_draco_mesh_compression"]}), "без стиснення"),
    ],
)
async def test_bad_model_rejected(manager, session, make_product, content, message):
    pid = (await make_product("Рюкзак", slug="r")).id
    r = await send(manager, pid, "model_upload", [("model", ("r.glb", content, "model/gltf-binary"))])
    assert message in r.text
    assert await urls(session, pid, "model") == []


async def test_model_size_limit_is_smaller_when_files_live_in_database(manager, make_product, monkeypatch):
    big = glb({"asset": {"extras": "x" * (9 * 1024 * 1024)}, "meshes": [{}]})
    spin.check_glb(big)
    monkeypatch.setattr(settings, "media_in_db", True)
    pid = (await make_product("Рюкзак", slug="r")).id
    r = await send(manager, pid, "model_upload", [("model", ("r.glb", big, "model/gltf-binary"))])
    assert "більша за 8 МБ" in r.text


async def test_spin_survives_lost_disk_and_leaves_with_product(manager, client, session, make_product, media_dir, monkeypatch):
    monkeypatch.setattr(settings, "media_in_db", True)
    product = await make_product("Рюкзак", slug="r")
    pid = product.id
    await send(manager, pid, "spin_upload", frames(12))
    await send(manager, pid, "model_upload", [("model", ("r.glb", glb(), "model/gltf-binary"))])
    every = [*await urls(session, pid), *await urls(session, pid, "model")]
    shutil.rmtree(media_dir)
    for u in every:
        assert (await client.get(u)).status_code == 200, u

    await session.delete(await session.get(Product, pid))
    await session.commit()
    assert await session.scalar(select(func.count()).select_from(MediaFile)) == 0


async def test_only_manager_can_upload(client, session, make_product):
    pid = (await make_product("Рюкзак", slug="r")).id
    await client.post(f"/admin/products/{pid}", data={"action": "spin_upload"}, files=frames(12))
    assert await urls(session, pid) == []
