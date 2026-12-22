"""Общие фикстуры для тестов.

Тесты работают на SQLite в памяти: Docker и PostgreSQL для них не нужны.
Каждый тест получает чистую базу.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from decimal import Decimal

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.db import get_session
from app.main import app
from app.models import Base, Category, Product, Variant


@pytest.fixture(autouse=True)
def media_dir(tmp_path, monkeypatch):
    """Фото в тестах пишуться в тимчасову папку, а не в справжню media."""
    from app.config import settings

    path = tmp_path / "media"
    monkeypatch.setattr(settings, "media_dir", str(path))
    return path


@pytest.fixture(autouse=True)
def no_real_vivat(monkeypatch):
    """Тести ніколи не ходять на справжній сайт Vivat і не запускають фоновий пошук фото самі."""
    from app import photos, vivat
    from app.config import settings

    monkeypatch.setattr(vivat, "transport", httpx2.MockTransport(lambda request: httpx2.Response(404)))
    monkeypatch.setattr(settings, "vivat_photos", False)
    monkeypatch.setattr(photos, "REQUEST_DELAY", 0)


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(
        "sqlite+aiosqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = override
    async with factory() as s:
        yield s
    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.fixture
async def client(session: AsyncSession) -> AsyncIterator[httpx2.AsyncClient]:
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


MakeCategory = Callable[..., Awaitable[Category]]
MakeProduct = Callable[..., Awaitable[Product]]


@pytest.fixture
def make_category(session: AsyncSession) -> MakeCategory:
    async def make(name: str = "Рюкзаки", slug: str = "riukzaky", **kw) -> Category:
        cat = Category(name=name, slug=slug, **kw)
        session.add(cat)
        await session.commit()
        return cat

    return make


@pytest.fixture
def make_product(session: AsyncSession) -> MakeProduct:
    """Создаёт товар с вариантами.

    variants — список словарей с полями Variant; по умолчанию один вариант
    за 100 грн с остатком 5.
    """

    async def make(
        name: str = "Рюкзак шкільний",
        slug: str | None = None,
        category: Category | None = None,
        variants: list[dict] | None = None,
        is_published: bool = True,
        **kw,
    ) -> Product:
        product = Product(
            name=name,
            slug=slug or name.lower().replace(" ", "-"),
            category=category,
            is_published=is_published,
            **kw,
        )
        for v in variants or [{"price": Decimal("100"), "stock": 5}]:
            product.variants.append(Variant(**v))
        session.add(product)
        await session.commit()
        return product

    return make


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Ліміти частоти живуть у пам'яті процесу: кожен тест починає з чистого аркуша."""
    from app import ratelimit

    ratelimit.admin_login.reset()
    ratelimit.orders.reset()
    ratelimit.bank_check.reset()
    ratelimit.stock_alerts.reset()
    yield
