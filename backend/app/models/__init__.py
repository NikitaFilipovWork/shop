"""Модели БД.

Каждую новую модель импортируйте здесь, чтобы Alembic увидел её
при автогенерации миграций.
"""

from app.db import Base
from app.models.alerts import StockAlert
from app.models.catalog import Category, Product, ProductImage, SpinFile, Variant
from app.models.media import MediaFile
from app.models.orders import DeliveryMethod, Order, OrderItem, OrderStatus
from app.models.payments import Payment

__all__ = [
    "Base",
    "Category",
    "DeliveryMethod",
    "MediaFile",
    "Order",
    "OrderItem",
    "OrderStatus",
    "Payment",
    "Product",
    "ProductImage",
    "SpinFile",
    "StockAlert",
    "Variant",
]
