"""Схемы ответов API каталога."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, PlainSerializer

# Деньги храним как Decimal (без ошибок округления), а в JSON отдаём числом.
Money = Annotated[Decimal, PlainSerializer(float, return_type=float)]


# Номер запису в базі (тип integer у PostgreSQL): більші числа — помилка запиту.
MAX_ID = 2**31 - 1
DbId = Annotated[int, Field(ge=1, le=MAX_ID)]


class CategoryOut(BaseModel):
    id: int
    name: str
    slug: str
    parent_id: int | None


class ColorOut(BaseModel):
    name: str
    hex: str | None


class ProductListItem(BaseModel):
    id: int
    slug: str
    name: str
    brand: str | None
    category_slug: str | None
    price: Money  # минимальная цена среди вариантов в наличии
    price_from: bool = False  # ціни варіантів різні: показуємо «від …»
    old_price: Money | None  # цена до скидки у самого дешёвого варианта
    in_stock: bool
    stock: int  # суммарный остаток
    colors: list[ColorOut]
    image: str | None
    is_featured: bool
    variant_id: int | None = None  # є, якщо у товару один варіант


class ProductPage(BaseModel):
    items: list[ProductListItem]
    total: int
    page: int
    page_size: int


class Offer(BaseModel):
    """Варіант, який покладемо в кошик одним натиском: найдешевший з наявних."""

    variant_id: int
    label: str
    price: Money
    old_price: Money | None
    stock: int
    image: str  # мініатюра
    photo: str  # велике фото


class ShowcaseItem(ProductListItem):
    offer: Offer


class ShowcaseCategory(BaseModel):
    name: str
    slug: str
    count: int  # усі товари розділу разом із підкатегоріями
    items: list[ShowcaseItem]  # лише в наявності та з фото, популярні — першими


class Showcase(BaseModel):
    categories: list[ShowcaseCategory]


class Facets(BaseModel):
    brands: list[str]
    colors: list[ColorOut]
    min_price: Money | None
    max_price: Money | None


class CategoryRef(BaseModel):
    name: str
    slug: str


class VariantOut(BaseModel):
    id: int
    sku: str | None
    color: str | None
    color_hex: str | None
    size: str | None
    price: Money
    old_price: Money | None
    stock: int
    in_stock: bool


class ImageOut(BaseModel):
    url: str
    thumb: str | None = None  # 480 px — для мініатюр галереї
    variant_id: int | None


class SpecOut(BaseModel):
    name: str
    value: str


class ProductDetail(BaseModel):
    id: int
    slug: str
    name: str
    description: str
    brand: str | None
    category: CategoryRef | None
    variants: list[VariantOut]
    images: list[ImageOut]
    specs: list[SpecOut]
    video_url: str | None
    spin: list[str] = []  # кадри 360° по колу; порожньо — не знімали
    model: str | None = None  # 3D-модель GLB
    notify_available: bool = False  # чи можемо надіслати лист «знову в наявності»


class VariantBrief(BaseModel):
    """Актуальні дані варіанта для кошика."""

    id: int
    product_slug: str
    name: str
    label: str
    price: Money
    old_price: Money | None
    stock: int
    image: str | None
