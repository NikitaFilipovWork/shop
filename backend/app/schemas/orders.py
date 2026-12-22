"""Схеми оформлення замовлення."""

import re
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    StringConstraints,
    model_validator,
)

from app.schemas.catalog import DbId, Money


def normalize_ua_phone(value: str) -> str:
    """Український мобільний/міський номер у форматі +380XXXXXXXXX."""
    if re.search(r"[^\d\s()+\-]", value):
        raise ValueError("Номер телефону може містити лише цифри")
    digits = re.sub(r"\D", "", value)
    if len(digits) == 10 and digits.startswith("0"):
        digits = "38" + digits
    if len(digits) != 12 or not digits.startswith("380"):
        raise ValueError("Вкажіть український номер, наприклад 067 123 45 67")
    return "+" + digits


Phone = Annotated[str, AfterValidator(normalize_ua_phone)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


class CustomerIn(BaseModel):
    name: Name
    phone: Phone
    email: Email | None = None


def _blank_to_none(value: str | None) -> str | None:
    return (value or "").strip() or None


Optional64 = Annotated[str | None, Field(max_length=64), AfterValidator(_blank_to_none)]


class DeliveryIn(BaseModel):
    method: Literal["pickup", "nova_poshta"]
    # ref — код із довідника Нової Пошти; порожній, якщо довідник не відповідав і адресу вписали вручну.
    city_ref: Optional64 = None
    city_name: Annotated[str | None, Field(max_length=200), AfterValidator(_blank_to_none)] = None
    warehouse_ref: Optional64 = None
    warehouse_name: Annotated[str | None, Field(max_length=300), AfterValidator(_blank_to_none)] = None

    @model_validator(mode="after")
    def _np_needs_address(self):
        if self.method == "nova_poshta" and not (self.city_name and self.warehouse_name):
            raise ValueError("Для Нової Пошти оберіть місто й відділення")
        return self


class OrderItemIn(BaseModel):
    variant_id: DbId
    qty: int = Field(ge=1, le=99)


class OrderIn(BaseModel):
    customer: CustomerIn
    delivery: DeliveryIn
    payment_method: Literal["online", "cod"] = "online"
    comment: str = Field("", max_length=1000)
    items: list[OrderItemIn] = Field(min_length=1, max_length=50)


class OrderCreated(BaseModel):
    number: str
    token: str
    status: str
    total: Money


class OrderItemOut(BaseModel):
    variant_id: int | None = None  # для «Повторити замовлення»; None — товар видалено
    product_name: str
    variant_label: str
    price: Money
    qty: int


class DeliveryOut(BaseModel):
    method: str
    city_name: str | None
    warehouse_name: str | None


class OrderOut(BaseModel):
    number: str
    status: str
    payment_method: str = "online"
    # Статус останньої спроби оплати LiqPay (None — ще не платили).
    payment_status: str | None = None
    total: Money
    items: list[OrderItemOut]
    delivery: DeliveryOut
    ttn: str | None = None  # номер накладної Нової Пошти, коли відправили


class StockProblem(BaseModel):
    variant_id: int
    requested: int
    available: int


class PaymentMethodsOut(BaseModel):
    """Які способи оплати зараз доступні покупцю."""

    online: bool
    cod: bool


class CheckoutFormOut(BaseModel):
    """LiqPay: фронтенд відправляє форму POST-ом на action."""

    kind: Literal["form"] = "form"
    action: str
    data: str
    signature: str


class CheckoutRedirectOut(BaseModel):
    """monobank: фронтенд перенаправляє покупця на url."""

    kind: Literal["redirect"] = "redirect"
    url: str
