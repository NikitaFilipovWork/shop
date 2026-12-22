"""Фото з Vivat для товарів без фото: перший раз — для всіх, потім — лише для нових."""

from decimal import Decimal
from pathlib import Path

import httpx2
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import selectinload

from app import photos, vivat
from app.models import Category, Product, ProductImage
from tests.images import image_bytes

D = Decimal
FIXTURES = Path(__file__).parent / "fixtures"
PRODUCT_PAGE = (FIXTURES / "vivat_product.html").read_text(encoding="utf-8")


def search_page(*skus: str) -> str:
    rows = "".join(
        f'<tr class="open-adap-info" data-attr-product="{i}"><td><table>'
        f"<tr><th>Артикул</th><td>{sku.lower()}</td></tr></table></td></tr>"
        for i, sku in enumerate(skus, start=100)
    )
    return f"<table>{rows}</table>"


def fake_vivat(known: dict[str, int], calls: list[str] | None = None, *, down: bool = False, info: str = ""):
    """known: артикул → скільки фото в нього на Vivat."""
    product_ids = {100 + i: sku for i, sku in enumerate(known)}

    def handler(request: httpx2.Request) -> httpx2.Response:
        if calls is not None:
            calls.append(str(request.url))
        if down:
            return httpx2.Response(503)
        path = request.url.path
        if path == "/filter":
            return httpx2.Response(200, text=search_page(*known))
        if path.startswith("/product/"):
            sku = product_ids[int(path.rsplit("/", 1)[1])]
            links = "".join(f'<a href="/images/800x800/image/LKImages/{sku}_{n:02}.jpg">' for n in range(1, known[sku] + 1))
            return httpx2.Response(200, text=info + links)
        if path.endswith(".jpg"):
            return httpx2.Response(200, content=image_bytes(color=(sum(path.encode()) * 37 % 255, 10, 10)))
        return httpx2.Response(404)

    return httpx2.MockTransport(handler)


async def load(session, name: str) -> Product:
    session.expire_all()
    return await session.scalar(
        select(Product).where(Product.name == name).options(
            selectinload(Product.images), selectinload(Product.variants), selectinload(Product.category)
        )
    )


async def run(session, transport, **kw) -> photos.PhotoReport:
    async with vivat.client(transport) as http:
        return await photos.fetch_vivat_photos(session, http=http, **kw)


async def test_photos_saved_for_products_without_photos(session, make_product, media_dir):
    await make_product("Ланчбокс", slug="l", variants=[{"sku": "DC25-160", "price": D("185"), "stock": 1}])

    report = await run(session, fake_vivat({"DC25-160": 2}))

    product = await load(session, "Ланчбокс")
    assert [i.sort_order for i in product.images] == [0, 1]
    assert all(i.variant_id is None for i in product.images)  # один варіант — фото спільні
    assert all(i.url.startswith(f"/media/products/{product.id}/") for i in product.images)
    assert len(list((media_dir / "products" / str(product.id)).iterdir())) == 2
    assert product.photo_search_at is not None
    assert (report.checked, report.found, report.images, report.not_found) == (1, 1, 2, [])


async def test_each_color_gets_its_own_photos(session, make_product):
    await make_product(
        "Папка 1207",
        slug="p",
        variants=[
            {"sku": "1207-02-A", "color": "Синій", "price": D("81"), "stock": 1},
            {"sku": "1207-04-A", "color": "Зелений", "price": D("81"), "stock": 1},
        ],
    )

    await run(session, fake_vivat({"1207-02-A": 1, "1207-04-A": 2}))

    product = await load(session, "Папка 1207")
    blue, green = product.variants
    assert sorted((i.variant_id, i.sort_order) for i in product.images) == [(blue.id, 0), (green.id, 1), (green.id, 2)]


async def test_not_found_reported_and_not_searched_again(session, make_product):
    await make_product("Брелок", slug="b", variants=[{"sku": "HP25-3001-1", "price": D("140"), "stock": 1}])

    report = await run(session, fake_vivat({}))
    assert report.not_found == ["Брелок (HP25-3001-1)"]

    calls: list[str] = []
    report = await run(session, fake_vivat({}, calls))
    assert calls == [] and report.checked == 0  # уже шукали — автоматично не повторюємо

    report = await run(session, fake_vivat({"HP25-3001-1": 1}), retry=True)  # кнопка «Шукати ще раз»
    assert report.found == 1
    assert len((await load(session, "Брелок")).images) == 1


async def test_existing_photos_are_never_touched(session, make_product):
    product = await make_product("Термос", slug="t", variants=[{"sku": "T-1", "price": D("599"), "stock": 1}])
    session.add(ProductImage(product_id=product.id, url="/media/manual.jpg", sort_order=0))
    await session.commit()
    calls: list[str] = []

    report = await run(session, fake_vivat({"T-1": 3}, calls), retry=True)

    assert (report.found, report.images) == (1, 0)
    assert not any(c.endswith(".jpg") for c in calls)
    assert [i.url for i in (await load(session, "Термос")).images] == ["/media/manual.jpg"]


# ---------- назва, категорія, характеристики ----------

INFO = """
<div class="row"><div class="col">Найменування товару:</div><div class="col">Ланчбокс DC</div></div>
<div class="row"><div class="col">Торгова марка:</div><div class="col"><img src="/Logo/logo_Kite.png" alt="KITE"></div></div>
<div class="row"><div class="col">Товарна група:</div><div class="col">Ланчбокси</div></div>
<div id="menu_properties"><div class="row"><div class="col">Вага, г:</div><div class="col">190</div></div></div>
<a href="https://www.youtube.com/watch?v=JMey_GsJAs4">
"""


async def test_fills_missing_info_and_keeps_our_price(session, make_product):
    await make_product("Ланчбокс DC DC25-160", slug="l", variants=[{"sku": "DC25-160", "price": D("185"), "stock": 1}])

    await run(session, fake_vivat({"DC25-160": 1}, info=INFO))

    product = await load(session, "Ланчбокс DC")  # назва без артикулу
    assert (product.brand, product.category.name, product.category.slug) == ("Kite", "Ланчбокси", "lanchboksy")
    assert product.specs == [{"name": "Вага, г", "value": "190"}]
    assert product.video_url == "https://www.youtube.com/watch?v=JMey_GsJAs4"
    assert product.vivat_url.endswith("/product/100")
    assert product.slug == "l"  # адреса сторінки не змінюється
    assert product.variants[0].price == D("185")


async def test_manual_edits_are_kept(session, make_product, make_category):
    ours = await make_category("Подарунки", slug="podarunky")
    await make_product(
        "Мій ланчбокс", slug="l", category=ours, brand="Мій бренд",
        variants=[{"sku": "DC25-160", "price": D("185"), "stock": 1}],
    )

    await run(session, fake_vivat({"DC25-160": 1}, info=INFO))

    product = await load(session, "Мій ланчбокс")
    assert (product.brand, product.category.name) == ("Мій бренд", "Подарунки")


async def test_same_group_uses_one_category(session, make_product, make_category):
    existing = await make_category("ланчбокси", slug="lb")  # уже є (регістр інший) — другу не створюємо
    for sku in ("A-1", "A-2"):
        await make_product(f"Товар {sku}", slug=sku.lower(), variants=[{"sku": sku, "price": D("1"), "stock": 1}])

    await run(session, fake_vivat({"A-1": 1, "A-2": 1}, info=INFO))

    session.expire_all()
    assert [c.name for c in await session.scalars(select(Category))] == ["ланчбокси"]
    products = list(await session.scalars(select(Product)))
    assert {p.category_id for p in products} == {(await session.scalar(select(Category.id)))}


async def test_colors_product_keeps_its_common_name(session, make_product):
    # На Vivat кожен колір — окремий товар зі своєю назвою; спільну назву моделі не псуємо.
    await make_product("Папка P-1", slug="p", variants=[
        {"sku": "P-1", "price": D("81"), "stock": 1}, {"sku": "P-2", "price": D("81"), "stock": 1},
    ])

    await run(session, fake_vivat({"P-1": 1, "P-2": 1}, info=INFO))

    assert (await load(session, "Папка P-1")).specs


async def test_vivat_down_stops_without_marking_products(session, make_product):
    await make_product("Ланчбокс", slug="l", variants=[{"sku": "DC25-160", "price": D("185"), "stock": 1}])

    report = await run(session, fake_vivat({"DC25-160": 1}, down=True))

    assert report.unavailable is True
    assert report.not_found == []
    assert (await load(session, "Ланчбокс")).photo_search_at is None  # наступного разу спробуємо знову


async def test_background_job_reports_progress(session, make_product, monkeypatch):
    await make_product("Ланчбокс", slug="l", variants=[{"sku": "DC25-160", "price": D("185"), "stock": 1}])
    monkeypatch.setattr(vivat, "transport", fake_vivat({"DC25-160": 1}))
    job = photos.PhotoJob()
    factory = async_sessionmaker(session.bind, expire_on_commit=False)

    assert job.start(factory) is True
    assert job.start(factory) is False  # уже йде — другий раз не запускаємо
    await job.task

    assert job.running is False
    assert job.report.found == 1 and job.report.total == 1
    assert job.finished_at is not None


async def test_broken_image_does_not_stop_the_search(session, make_product):
    """Одне пошкоджене фото на Vivat раніше зупиняло пошук для всіх наступних товарів — і щоразу на тому ж місці."""
    await make_product("Битий", slug="a", variants=[{"sku": "BAD-1", "price": D("1"), "stock": 1}])
    await make_product("Ланчбокс", slug="l", variants=[{"sku": "DC25-160", "price": D("185"), "stock": 1}])
    good = fake_vivat({"BAD-1": 1, "DC25-160": 1})

    def handler(request):
        if "BAD-1_" in request.url.path:
            return httpx2.Response(200, content=b"\xff\xd8\xff broken")
        return good.handler(request)

    report = await run(session, httpx2.MockTransport(handler))

    assert (report.checked, report.found, report.images) == (2, 2, 1)  # товар знайшовся, лише фото бите
    assert len((await load(session, "Ланчбокс")).images) == 1


async def test_vivat_refusing_search_is_not_not_found(session, make_product):
    """403 замість пошуку — це «спробувати пізніше», а не «фото немає»."""
    await make_product("Ланчбокс", slug="l", variants=[{"sku": "DC25-160", "price": D("185"), "stock": 1}])

    report = await run(session, httpx2.MockTransport(lambda r: httpx2.Response(403)))

    assert report.unavailable is True
    assert (await load(session, "Ланчбокс")).photo_search_at is None


async def test_interrupted_search_continues_by_itself(session, make_product, monkeypatch):
    """Магазин перезапустили під час пошуку: решту товарів дошукуємо самі, без нового імпорту."""
    from app import housekeeping
    from app.config import settings

    await make_product("Ланчбокс", slug="l", variants=[{"sku": "DC25-160", "price": D("185"), "stock": 1}])
    monkeypatch.setattr(vivat, "transport", fake_vivat({"DC25-160": 1}))
    job = photos.PhotoJob()
    monkeypatch.setattr(photos, "photo_job", job)
    factory = async_sessionmaker(session.bind, expire_on_commit=False)

    await housekeeping.run_once(factory)
    assert job.task is None  # пошук вимкнено в налаштуваннях

    monkeypatch.setattr(settings, "vivat_photos", True)
    await housekeeping.run_once(factory)
    await job.task
    assert len((await load(session, "Ланчбокс")).images) == 1

    finished = job.finished_at
    await housekeeping.run_once(factory)  # шукати більше нічого — звіт останнього пошуку не затираємо
    assert job.finished_at == finished


async def test_same_photo_twice_is_saved_once(session, make_product):
    """На Vivat перше фото часто лежить двічі під різними іменами."""
    await make_product("Ланчбокс", slug="l", variants=[{"sku": "DC25-160", "price": D("185"), "stock": 1}])
    good = fake_vivat({"DC25-160": 3})

    def handler(request):
        if request.url.path.endswith(".jpg"):  # усі три фото — однакові
            return httpx2.Response(200, content=image_bytes())
        return good.handler(request)

    assert (await run(session, httpx2.MockTransport(handler))).images == 1


def test_vivat_placeholder_is_not_a_photo():
    page = '<a href="/images/800x800/image/LKImages/clip_800_800.png"><a href="/images/800x800/image/a.jpg">'
    assert vivat.parse_images(page, "https://v") == ["https://v/images/800x800/image/a.jpg"]


def test_vivat_service_marks_are_dropped():
    """Зірочка в назві й «Статус: Хіт продаж» — позначки Vivat для своїх, покупцю вони не потрібні."""
    page = (
        '<div class="col">Найменування товару:</div><div class="col">*Сумка 1007-4</div>'
        '<div id="menu_properties"><div class="col">Статус</div><div class="col">Хіт продаж</div>'
        '<div class="col">Вага, г</div><div class="col">170</div>'
    )
    product = vivat.parse_product(page, "u")
    assert product.name == "Сумка 1007-4"
    assert product.specs == [{"name": "Вага, г", "value": "170"}]


async def test_saved_duplicates_and_marks_are_cleaned(session, make_product, media_dir):
    """Те, що вже завантажили раніше: прибираємо повтори фото, зірочку й «Статус»."""
    from app import media

    p = await make_product("*Сумка", slug="s", vivat_url="https://v/1", specs=[{"name": "Статус", "value": "Новинка"}, {"name": "Вага", "value": "1"}])
    own = await make_product("*Власна назва", slug="o")
    urls = [media.save_image(p.id, image_bytes()), media.save_image(p.id, image_bytes()), media.save_image(p.id, image_bytes(color=(1, 2, 3)))]
    session.add_all(ProductImage(product_id=p.id, url=u, sort_order=i) for i, u in enumerate(urls))
    await session.commit()

    assert await photos.clean_saved(session) == 1
    assert await photos.clean_saved(session) == 0

    fixed = await load(session, "Сумка")
    assert [i.url for i in fixed.images] == [urls[0], urls[2]]
    assert fixed.specs == [{"name": "Вага", "value": "1"}]
    assert not media._path(urls[1]).exists()
    assert (await load(session, "*Власна назва")).id == own.id
