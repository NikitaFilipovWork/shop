"""Каталог: категории, товары (модели Торгсофта), варианты, фото.

Связь с Торгсофтом:
- Product.torgsoft_model_id = ModelGoodID (модель: «рюкзак X»)
- Variant.torgsoft_id       = GoodID      (складская позиция: «рюкзак X, синий»)
Остаток и цена живут на варианте, потому что в Торгсофте они у каждого GoodID свои.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    products: Mapped[list["Product"]] = relationship(back_populates="category")
    parent: Mapped["Category | None"] = relationship(remote_side=[id])

    def __repr__(self) -> str:
        return f"<Category {self.slug}>"

    def __str__(self) -> str:
        return self.name


class Product(TimestampMixin, Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(500))
    # Название в нижнем регистре для поиска. Заполняется автоматически из name:
    # так поиск без учёта регистра работает и для кириллицы в любой БД.
    name_search: Mapped[str] = mapped_column(String(500), default="", index=True)
    slug: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    brand: Mapped[str | None] = mapped_column(String(100), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), index=True)

    # Галочка «продавать на сайте». Новые товары из Торгсофта приходят скрытыми.
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    # Показывать в «Популярних товарах» на главной.
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False)

    torgsoft_model_id: Mapped[int | None] = mapped_column(Integer, unique=True)
    # Характеристики для таблиці на сторінці товару: [{"name": "Вага, г", "value": "790"}, ...]
    specs: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list, server_default="[]")
    video_url: Mapped[str | None] = mapped_column(String(300))  # відео на YouTube

    # Коли шукали фото на Vivat (показуємо «не знайдено» лише для тих, кого вже шукали).
    photo_search_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Коли шукали дані на Vivat. Пусто — ще не шукали (новий товар), автоматичний пошук його візьме.
    vivat_info_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Сторінка товару на Vivat; пусто — не знайшли.
    vivat_url: Mapped[str | None] = mapped_column(String(300))

    category: Mapped[Category | None] = relationship(back_populates="products")
    variants: Mapped[list["Variant"]] = relationship(
        back_populates="product", cascade="all, delete-orphan", order_by="Variant.id"
    )
    images: Mapped[list["ProductImage"]] = relationship(
        back_populates="product", cascade="all, delete-orphan", order_by="ProductImage.sort_order"
    )
    spin_files: Mapped[list["SpinFile"]] = relationship(
        back_populates="product", cascade="all, delete-orphan", order_by="SpinFile.sort_order"
    )

    @validates("name")
    def _fill_name_search(self, _key: str, value: str) -> str:
        self.name_search = value.casefold()
        return value

    def __repr__(self) -> str:
        return f"<Product {self.slug}>"

    def __str__(self) -> str:  # так товар показывается в админке
        return self.name


class Variant(TimestampMixin, Base):
    __tablename__ = "variants"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)

    sku: Mapped[str | None] = mapped_column(String(30), index=True)  # Articul
    barcode: Mapped[str | None] = mapped_column(String(40), index=True)
    color: Mapped[str | None] = mapped_column(String(50))  # Color
    color_hex: Mapped[str | None] = mapped_column(String(7))  # для кружочка цвета на сайте
    size: Mapped[str | None] = mapped_column(String(20))  # TheSize: «500 мл», «15 л»

    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # RetailPrice
    old_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))  # цена до скидки
    stock: Mapped[int] = mapped_column(Integer, default=0)  # WarehouseQuantity

    torgsoft_id: Mapped[int | None] = mapped_column(Integer, unique=True)  # GoodID

    product: Mapped[Product] = relationship(back_populates="variants")

    def __repr__(self) -> str:
        return f"<Variant {self.sku or self.id} {self.color or ''}>"

    def __str__(self) -> str:
        parts = [p for p in (self.color, self.size) if p]
        return " / ".join(parts) or (self.sku or f"Варіант {self.id}")


class ProductImage(Base):
    __tablename__ = "product_images"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    # Фото конкретного цвета; пусто — общее фото товара.
    variant_id: Mapped[int | None] = mapped_column(ForeignKey("variants.id", ondelete="SET NULL"))
    url: Mapped[str] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    product: Mapped[Product] = relationship(back_populates="images")


class SpinFile(Base):
    """Товар, який можна крутити: кадр 360° (kind=frame, за порядком) або 3D-модель (kind=model). Див. app/spin.py."""

    __tablename__ = "spin_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    url: Mapped[str] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    product: Mapped[Product] = relationship(back_populates="spin_files")
