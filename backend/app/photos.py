"""Фото з Vivat для товарів без фото.

Правило одне: шукаємо лише для товарів, у яких фото ще немає.
- Автоматично (після «Застосувати» в імпорті) — лише ті, кого ще не шукали: тобто нові товари.
- Кнопка «Шукати ще раз» (retry=True) — усі без фото, навіть ті, кого вже шукали.
Товари з фото (з Vivat чи завантаженими вручну) ніколи не чіпаємо.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx2
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app import media, vivat
from app.models import Product, ProductImage

log = logging.getLogger(__name__)
MAX_PER_VARIANT = 5
# Пауза між товарами, щоб не навантажувати сайт Vivat (у тестах 0).
REQUEST_DELAY = 0.3


@dataclass
class PhotoReport:
    total: int = 0  # скільки товарів треба перевірити
    checked: int = 0
    found: int = 0  # товарів, що отримали фото
    images: int = 0
    not_found: list[str] = field(default_factory=list)
    unavailable: bool = False  # Vivat не відповідав — пошук зупинено


def _label(product: Product) -> str:
    skus = ", ".join(v.sku for v in product.variants if v.sku)
    return f"{product.name} ({skus})" if skus else product.name


async def fetch_vivat_photos(
    session: AsyncSession,
    *,
    http: httpx2.AsyncClient,
    retry: bool = False,
    report: PhotoReport | None = None,
    delay: float = 0,
) -> PhotoReport:
    report = report or PhotoReport()
    query = select(Product.id).where(~Product.images.any()).order_by(Product.id)
    if not retry:
        query = query.where(Product.photo_search_at.is_(None))
    product_ids = list(await session.scalars(query))
    report.total = len(product_ids)

    for product_id in product_ids:
        product = await session.scalar(
            select(Product)
            .where(Product.id == product_id, ~Product.images.any())  # поки чекали, могли додати вручну
            .options(selectinload(Product.variants))
        )
        if product is None:
            report.checked += 1
            continue
        with_sku = [v for v in product.variants if v.sku]
        saved: list[str] = []
        try:
            for variant in with_sku:
                urls = (await vivat.find_images(http, variant.sku))[:MAX_PER_VARIANT]
                for content in await asyncio.gather(*(vivat.download(http, url) for url in urls)):
                    if not content:
                        continue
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

        product.photo_search_at = datetime.now(UTC)
        await session.commit()
        report.checked += 1
        if saved:
            report.found += 1
            report.images += len(saved)
        else:
            report.not_found.append(_label(product))
        if delay:
            await asyncio.sleep(delay)
    return report


async def has_new(session: AsyncSession) -> bool:
    """Чи є товари без фото, яких ще не шукали."""
    query = select(Product.id).where(~Product.images.any(), Product.photo_search_at.is_(None)).limit(1)
    return await session.scalar(query) is not None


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
