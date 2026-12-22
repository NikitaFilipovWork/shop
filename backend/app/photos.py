"""Фото й дані з Vivat: назва, бренд, категорія, характеристики, відео.

Правило одне: лише доповнюємо те, чого бракує. Наявні фото, категорію, бренд,
характеристики й ціну не змінюємо ніколи.
- Автоматично (після «Застосувати» в імпорті) — лише ті, кого ще не шукали: тобто нові товари.
- Кнопка «Шукати ще раз» (retry=True) — усі без фото або ще не знайдені на Vivat.
"""

import asyncio
import hashlib
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx2
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app import media, vivat
from app.categories import department_slug
from app.models import Category, Product, ProductImage
from app.text import slugify

log = logging.getLogger(__name__)
MAX_PER_VARIANT = 12
# Пауза між товарами, щоб не навантажувати сайт Vivat (у тестах 0).
REQUEST_DELAY = 0.3


@dataclass
class PhotoReport:
    total: int = 0  # скільки товарів треба перевірити
    checked: int = 0
    found: int = 0  # товарів, знайдених на Vivat
    images: int = 0  # нових фото
    not_found: list[str] = field(default_factory=list)
    unavailable: bool = False  # Vivat не відповідав — пошук зупинено


def _label(product: Product) -> str:
    skus = ", ".join(v.sku for v in product.variants if v.sku)
    return f"{product.name} ({skus})" if skus else product.name


async def _category_id(session: AsyncSession, group: str) -> int:
    """Категорія з назвою групи Vivat; немає — створюємо."""
    group = group[:100]
    categories = list(await session.scalars(select(Category)))
    for category in categories:
        if category.name.casefold() == group.casefold():
            return category.id
    base = slugify(group, fallback="katehoriia")[:90]
    taken, slug, n = {c.slug for c in categories}, base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    # Дрібна група — у свій великий розділ; якщо такого немає, стає розділом сама (після основних).
    department = next((c for c in categories if c.slug == department_slug(group) and c.parent_id is None), None)
    category = Category(name=group, slug=slug, sort_order=100, parent_id=department.id if department else None)
    session.add(category)
    await session.flush()
    return category.id


async def _fill_info(session: AsyncSession, product: Product, info: vivat.VivatProduct) -> None:
    """Заповнюємо лише порожнє: те, що менеджер вписав сам, лишається."""
    product.vivat_url = product.vivat_url or info.url
    product.brand = product.brand or (info.brand[:100] if info.brand else None)
    product.specs = product.specs or info.specs
    product.video_url = product.video_url or info.video_url
    if product.category_id is None and info.group:
        product.category_id = await _category_id(session, info.group)
    # Назва з Торгсофту містить артикул («Ланчбокс DC DC25-160») — беремо чисту з Vivat.
    # Без артикулу — її вже змінили вручну. Кілька кольорів — у Vivat назва лише одного з них.
    skus = [v.sku for v in product.variants if v.sku]
    if info.name and len(product.variants) == 1 and skus and skus[0].casefold() in product.name.casefold():
        product.name = info.name[:500]


async def fetch_vivat_photos(
    session: AsyncSession,
    *,
    http: httpx2.AsyncClient,
    retry: bool = False,
    report: PhotoReport | None = None,
    delay: float = 0,
) -> PhotoReport:
    report = report or PhotoReport()
    query = select(Product.id).order_by(Product.id)
    if retry:
        query = query.where(or_(~Product.images.any(), Product.vivat_url.is_(None)))
    else:
        query = query.where(Product.vivat_info_at.is_(None))
    product_ids = list(await session.scalars(query))
    report.total = len(product_ids)

    for product_id in product_ids:
        product = await session.scalar(
            select(Product)
            .where(Product.id == product_id)
            .options(selectinload(Product.variants), selectinload(Product.images))
        )
        if product is None:  # поки чекали, товар видалили
            report.checked += 1
            continue
        with_sku = [v for v in product.variants if v.sku]
        need_photos = not product.images
        label = _label(product)
        saved: list[str] = []
        found = False
        try:
            for variant in with_sku:
                info = await vivat.find_product(http, variant.sku)
                if info is None:
                    continue
                found = True
                await _fill_info(session, product, info)
                urls = info.images[:MAX_PER_VARIANT] if need_photos else []
                seen: set[str] = set()  # те саме фото буває на Vivat двічі під різними іменами
                for content in await asyncio.gather(*(vivat.download(http, url) for url in urls)):
                    digest = hashlib.sha256(content or b"").hexdigest()
                    if not content or digest in seen:
                        continue
                    seen.add(digest)
                    try:
                        local = await asyncio.to_thread(media.save_image, product.id, content)
                    except ValueError as e:  # одне пошкоджене фото не зупиняє решту
                        log.warning("Фото %s пропущено: %s", variant.sku, e)
                        continue
                    saved.append(local)
                    session.add(
                        ProductImage(
                            product_id=product.id,
                            variant_id=variant.id if len(with_sku) > 1 else None,
                            url=local,
                            sort_order=len(saved) - 1,
                        )
                    )
        except vivat.VivatUnavailable:
            await session.rollback()
            for local in saved:
                media.delete_image(local)
            report.unavailable = True
            break

        product.photo_search_at = product.vivat_info_at = datetime.now(UTC)
        await session.commit()
        report.checked += 1
        report.images += len(saved)
        if found:
            report.found += 1
        else:
            report.not_found.append(label)
        if delay:
            await asyncio.sleep(delay)
    return report


async def has_new(session: AsyncSession) -> bool:
    """Чи є товари, яких ще не шукали на Vivat."""
    query = select(Product.id).where(Product.vivat_info_at.is_(None)).limit(1)
    return await session.scalar(query) is not None


# Заставка Vivat «V» після нашого стискання: раніше вона зберігалася як фото товару.
PLACEHOLDER_SHA256 = "8b33a296c19c950bdc3032efebedbc3f1f19290e5a68735a3ed6fe1c3d03ee4a"


async def clean_saved(session: AsyncSession) -> int:
    """Прибрати з товарів, заповнених з Vivat, повтори фото, заставку й службові позначки. Повертає, скільки товарів виправлено."""
    products = await session.scalars(
        select(Product).where(Product.vivat_url.is_not(None)).options(selectinload(Product.images))
    )
    fixed, unwanted = 0, []
    for p in products:
        before = (p.name, p.specs, len(p.images))
        p.name = vivat.clean_name(p.name) or p.name
        p.specs = [s for s in p.specs if s["name"].casefold() not in vivat.HIDDEN_SPECS]
        seen: set[tuple[int | None, str]] = set()
        for image in list(p.images):
            path = media._path(image.url)
            if path is None or not path.is_file():
                continue
            key = (image.variant_id, hashlib.sha256(path.read_bytes()).hexdigest())
            if key in seen or key[1] == PLACEHOLDER_SHA256:
                p.images.remove(image)
                unwanted.append(image.url)
            seen.add(key)
        fixed += before != (p.name, p.specs, len(p.images))
    await session.commit()
    for url in unwanted:
        media.delete_image(url)
    return fixed


class PhotoJob:
    """Пошук фото у фоні: сторінка в адмінці не чекає, поки обійдемо сотні товарів."""

    def __init__(self) -> None:
        self.task: asyncio.Task | None = None
        self.report: PhotoReport | None = None
        self.retry = False
        self.started_at: datetime | None = None
        self.finished_at: datetime | None = None
        self.error: str | None = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    def start(self, session_maker: async_sessionmaker, *, retry: bool = False) -> bool:
        if self.running:
            return False
        self.report = PhotoReport()
        self.retry = retry
        self.started_at, self.finished_at, self.error = datetime.now(UTC), None, None
        self.task = asyncio.create_task(self._run(session_maker, retry))
        return True

    async def _run(self, session_maker: async_sessionmaker, retry: bool) -> None:
        try:
            async with session_maker() as session, vivat.client() as http:
                await fetch_vivat_photos(session, http=http, retry=retry, report=self.report, delay=REQUEST_DELAY)
        except Exception as e:  # не губимо помилку мовчки: її видно на сторінці «Фото з Vivat»
            self.error = str(e) or e.__class__.__name__
        finally:
            self.finished_at = datetime.now(UTC)


photo_job = PhotoJob()
