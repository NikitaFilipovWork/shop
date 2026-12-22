"""Тестовые товары для разработки, пока каталог не загружен из Торгсофта.

Запуск (из папки backend):
    uv run python -m app.seed           # добавить пробные товары
    uv run python -m app.seed --clean   # убрать их (так стартует магазин в Docker)

Повторный запуск ничего не дублирует: существующие категории и товары
(по slug) пропускаются. Названия и цены — примеры, не реальные данные магазина.
"""

import asyncio
import sys
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import media, photos
from app.db import SessionLocal
from app.models import Category, Product, Variant

CATEGORIES = [
    ("Рюкзаки", "riukzaky"),
    ("Сумки", "sumky"),
    ("Пенали", "penaly"),
    ("Пляшки для води", "pliashky"),
    ("Термоси", "termosy"),
    ("Канцелярія", "kantseliariia"),
]

BLUE = ("Синій", "#4C5BD4")
PINK = ("Рожевий", "#E86A92")
BLACK = ("Чорний", "#2F3640")
GREY = ("Сірий", "#9AA3B5")
MINT = ("М'ятний", "#7CC6B8")
YELLOW = ("Жовтий", "#F2B33D")

# (категорія, slug, назва, бренд, популярний, опис, [(колір, розмір, ціна, стара ціна, залишок)])
PRODUCTS = [
    ("riukzaky", "riukzak-karkasnyi-1-4-klas-15l", "Рюкзак шкільний каркасний, 1–4 клас, 15 л", "Kite", True,
     "Ортопедична спинка, світловідбивачі, для зросту 115–130 см.",
     [(BLUE, "15 л", 2399, 2899, 5), (PINK, "15 л", 2399, 2899, 1), (BLACK, "15 л", 2399, 2899, 0)]),
    ("riukzaky", "riukzak-miskyi-20l-noutbuk", "Рюкзак міський 20 л з відділом для ноутбука", "GoPack", True,
     "Для старшокласників і студентів, відділ для ноутбука до 15.6″.",
     [(BLACK, "20 л", 1799, None, 7), (GREY, "20 л", 1799, None, 3)]),
    ("riukzaky", "riukzak-pidlitkovyi-5-9-klas", "Рюкзак підлітковий, 5–9 клас, 18 л", "Kite", False,
     "Два відділення, бічні кишені для пляшки.",
     [(BLUE, "18 л", 1599, 1899, 4), (BLACK, "18 л", 1599, 1899, 6)]),
    ("riukzaky", "riukzak-doshkilnyi-8l", "Рюкзак дошкільний 8 л", "Kite", False,
     "Легкий рюкзак для садочка.",
     [(PINK, "8 л", 699, None, 8), (MINT, "8 л", 699, None, 2)]),
    ("sumky", "sumka-dlia-vzuttia", "Сумка для взуття на шнурку", "Kite", False,
     "Водовідштовхувальна тканина.",
     [(BLUE, None, 249, None, 12), (MINT, None, 249, None, 5), (BLACK, None, 249, None, 9)]),
    ("sumky", "sumka-bananka", "Сумка-бананка", "GoPack", False,
     "Регульований ремінь, дві кишені.",
     [(BLACK, None, 449, 599, 3)]),
    ("penaly", "penal-knyzhka-2-viddilennia", "Пенал-книжка на 2 відділення", "Kite", True,
     "Без наповнення.",
     [(BLACK, None, 289, None, 10), (BLUE, None, 289, None, 4)]),
    ("penaly", "penal-tubus-sylikonovyi", "Пенал-тубус силіконовий", "Axent", False,
     "М'який силікон, легко мити.",
     [(YELLOW, None, 159, None, 3), (MINT, None, 159, None, 6), (PINK, None, 159, None, 2), (BLUE, None, 159, None, 0)]),
    ("pliashky", "pliashka-500-tritan", "Пляшка для води 500 мл, тритан, без BPA", "Kite", True,
     "Кнопка-фіксатор, можна мити в посудомийці.",
     [(MINT, "500 мл", 349, None, 14), (YELLOW, "500 мл", 349, None, 6), (GREY, "500 мл", 349, None, 0), (PINK, "500 мл", 349, None, 5)]),
    ("pliashky", "pliashka-800-sportyvna", "Пляшка спортивна 800 мл", "GoPack", False,
     "Шкала об'єму, ремінець для перенесення.",
     [(GREY, "800 мл", 399, 459, 4)]),
    ("termosy", "termos-350-knopka", "Термос 350 мл з кнопкою, нержавіюча сталь", "Kite", True,
     "Тримає тепло до 12 годин.",
     [(BLACK, "350 мл", 599, 699, 2), (GREY, "350 мл", 599, 699, 5), (PINK, "350 мл", 599, 699, 1)]),
    ("termosy", "termochashka-400-trubochka", "Термочашка 400 мл з трубочкою", "Kite", False,
     "Силіконова трубочка, захист від проливання.",
     [(PINK, "400 мл", 449, None, 0), (MINT, "400 мл", 449, None, 0)]),
    ("termosy", "termos-dlia-yizhi-500", "Термос для їжі 500 мл", "Axent", False,
     "Широке горло, складна ложка в кришці.",
     [(BLUE, "500 мл", 749, None, 3)]),
    ("kantseliariia", "shchodennyk-tverda-obkladynka", "Щоденник шкільний, тверда обкладинка", "Kite", False,
     "48 аркушів, українська мова.",
     [(BLUE, None, 189, None, 20), (PINK, None, 189, None, 15)]),
]


async def seed(session: AsyncSession) -> None:
    existing_cats = {c.slug: c for c in await session.scalars(select(Category))}
    for i, (name, slug) in enumerate(CATEGORIES):
        if slug not in existing_cats:
            existing_cats[slug] = Category(name=name, slug=slug, sort_order=i)
            session.add(existing_cats[slug])

    existing_products = set(await session.scalars(select(Product.slug)))
    for cat_slug, slug, name, brand, featured, description, variants in PRODUCTS:
        if slug in existing_products:
            continue
        product = Product(
            name=name,
            slug=slug,
            brand=brand,
            description=description,
            category=existing_cats[cat_slug],
            is_published=True,
            is_featured=featured,
        )
        for (color, color_hex), size, price, old_price, stock in variants:
            product.variants.append(
                Variant(
                    color=color,
                    color_hex=color_hex,
                    size=size,
                    price=Decimal(price),
                    old_price=Decimal(old_price) if old_price else None,
                    stock=stock,
                )
            )
        session.add(product)

    await session.commit()


async def ensure_categories(session: AsyncSession) -> None:
    """Базові категорії для нового магазину: за ними імпорт розкладає товари. Є хоч одна своя — не втручаємось."""
    if await session.scalar(select(Category.id).limit(1)) is None:
        session.add_all(Category(name=name, slug=slug, sort_order=i) for i, (name, slug) in enumerate(CATEGORIES))
        await session.commit()


async def remove_samples(session: AsyncSession) -> int:
    """Прибрати пробні товари. Товар з артикулом, штрихкодом чи кодом Торгсофту — справжній, лишаємо."""
    names = {slug: name for _, slug, name, *_ in PRODUCTS}
    found = await session.scalars(
        select(Product)
        .where(Product.slug.in_(names), Product.torgsoft_model_id.is_(None))
        .options(selectinload(Product.variants), selectinload(Product.images))
    )
    samples = [
        p for p in found
        if p.name == names[p.slug] and not any(v.sku or v.barcode or v.torgsoft_id is not None for v in p.variants)
    ]
    urls = [image.url for p in samples for image in p.images]
    for p in samples:
        await session.delete(p)
    await session.commit()
    for url in urls:
        media.delete_image(url)
    return len(samples)


async def main() -> None:
    async with SessionLocal() as session:
        if "--clean" in sys.argv:
            await ensure_categories(session)
            if removed := await remove_samples(session):
                print(f"Пробні товари прибрано: {removed}.")
            if fixed := await photos.clean_saved(session):
                print(f"Виправлено дані з Vivat у товарах: {fixed}.")
            return
        await seed(session)
    print(f"Готово: {len(CATEGORIES)} категорій, {len(PRODUCTS)} товарів (наявні пропущено).")


if __name__ == "__main__":
    asyncio.run(main())
