"""Модели БД.

Каждую новую модель импортируйте здесь, чтобы Alembic увидел её
при автогенерации миграций.
"""

from app.db import Base
from app.models.catalog import Category, Product, ProductImage, Variant
from app.models.orders import DeliveryMethod, Order, OrderItem, OrderStatus

__all__ = [
    "Base",
    "Category",
    "DeliveryMethod",
    "Order",
    "OrderItem",
    "OrderStatus",
    "Product",
    "ProductImage",
    "Variant",
]
