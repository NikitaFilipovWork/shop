"""Дані для головної сторінки адмінки: скільки продали, що зробити, що закінчується, що не налаштовано."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import backups
from app.config import settings
from app.models import Order, OrderItem, OrderStatus, Payment, Product, StockAlert, Variant
from app.services.stock import HELD

KYIV = ZoneInfo("Europe/Kyiv")

# Умови спільні з фільтрами списків в адмінці: число на головній і список за посиланням завжди збігаються.
NO_TTN = (Order.status == OrderStatus.shipped) & (Order.delivery_method == "nova_poshta") & Order.np_ttn.is_(None)
NOT_IN_TORGSOFT = Order.in_torgsoft.is_(False) & Order.status.in_(HELD)
# Гроші отримано, а товар не поїде (або заплатили двічі): їх треба повернути.
NEEDS_REFUND = (Payment.status == "success") & (
    (Payment.error != "") | Payment.order.has(Order.status == OrderStatus.cancelled)
)
HIDDEN_IN_STOCK = Product.is_published.is_(False) & Product.variants.any(Variant.stock > 0)
NO_PHOTO = Product.is_published.is_(True) & ~Product.images.any()

TO_CONFIRM = (Order.status == OrderStatus.new) & (Order.payment_method == "cod")
UNPAID = (Order.status == OrderStatus.new) & (Order.payment_method == "online")

SALES_DAYS = 30
RESTOCK_DAYS = 14  # радимо замовити, якщо залишку не вистачить на два тижні


@dataclass
class Sales:
    label: str
    total: Decimal
    orders: int

    @property
    def average(self) -> Decimal:
        return self.total / self.orders if self.orders else Decimal(0)


@dataclass
class Todo:
    key: str
    label: str
    url: str
    count: int
    urgent: bool = False


@dataclass
class Sold:
    variant_id: int
    name: str
    label: str
    sold: int
    stock: int


@dataclass
class Waiting:
    """Скільки покупців просили повідомити про товар."""

    name: str
    label: str
    people: int


@dataclass
class Check:
    name: str
    ok: bool
    hint: str


@dataclass
class Dashboard:
    sales: list[Sales]
    todo: list[Todo]
    top: list[Sold] = field(default_factory=list)
    restock: list[Sold] = field(default_factory=list)
    waiting: list[Waiting] = field(default_factory=list)


async def _sales(session: AsyncSession, now: datetime) -> list[Sales]:
    midnight = now.astimezone(KYIV).replace(hour=0, minute=0, second=0, microsecond=0)
    result = []
    for label, days in (("Сьогодні", 1), ("За 7 днів", 7), (f"За {SALES_DAYS} днів", SALES_DAYS)):
        since = (midnight - timedelta(days=days - 1)).astimezone(UTC)
        total, orders = (
            await session.execute(
                select(func.coalesce(func.sum(Order.total), 0), func.count()).where(
                    Order.status.in_(HELD), Order.paid_at >= since
                )
            )
        ).one()
        result.append(Sales(label, Decimal(total), orders))
    return result


async def _count(session: AsyncSession, model, condition: ColumnElement[bool]) -> int:
    return await session.scalar(select(func.count()).select_from(model).where(condition)) or 0


async def _todo(session: AsyncSession) -> list[Todo]:
    plan = [
        ("refund", "Повернути гроші покупцям", "/admin/payment/list?refund=yes", Payment, NEEDS_REFUND, True),
        ("confirm", "Підтвердити по телефону (оплата при отриманні)", "/admin/orders?stage=confirm", Order,
         TO_CONFIRM, True),
        ("paid", "Зібрати замовлення (оплачені)", "/admin/orders?stage=pack", Order, Order.status == OrderStatus.paid, True),
        ("processing", "Відправити або видати зібране", "/admin/orders?stage=send", Order,
         Order.status == OrderStatus.processing, False),
        ("no_ttn", "Вписати ТТН: відправлено без накладної", "/admin/orders?stage=no_ttn", Order, NO_TTN, False),
        ("torgsoft", "Провести продажі в Торгсофті", "/admin/orders?stage=torgsoft", Order, NOT_IN_TORGSOFT, False),
        ("unpaid", "Чекають на оплату (можна зателефонувати)", "/admin/orders?stage=unpaid", Order,
         UNPAID, False),
        ("no_photo", "Додати фото: товари на сайті без фото", "/admin/products?show=site_no_photo", Product,
         NO_PHOTO, False),
        ("hidden", "Показати на сайті: є на складі, але приховані", "/admin/products?show=hidden_stock", Product,
         HIDDEN_IN_STOCK, False),
    ]
    return [
        Todo(key, label, url, await _count(session, model, condition), urgent)
        for key, label, url, model, condition, urgent in plan
    ]


async def _sold(session: AsyncSession, now: datetime) -> list[Sold]:
    sold = func.sum(OrderItem.qty)
    rows = await session.execute(
        select(Variant.id, Product.name, Variant.color, Variant.size, sold, Variant.stock)
        .join(OrderItem, OrderItem.variant_id == Variant.id)
        .join(Order, Order.id == OrderItem.order_id)
        .join(Product, Product.id == Variant.product_id)
        .where(Order.status.in_(HELD), Order.paid_at >= (now - timedelta(days=SALES_DAYS)).astimezone(UTC))
        .group_by(Variant.id, Product.name, Variant.color, Variant.size, Variant.stock)
        .order_by(sold.desc(), Variant.id)
    )
    return [
        Sold(vid, name, " / ".join(filter(None, (color, size))), int(qty), stock)
        for vid, name, color, size, qty, stock in rows
    ]


async def _waiting(session: AsyncSession) -> list[Waiting]:
    people = func.count(StockAlert.id)
    rows = await session.execute(
        select(Product.name, Variant.color, Variant.size, people)
        .select_from(StockAlert)
        .join(Variant, Variant.id == StockAlert.variant_id)
        .join(Product, Product.id == Variant.product_id)
        .group_by(Variant.id, Product.name, Variant.color, Variant.size)
        .order_by(people.desc(), Variant.id)
        .limit(10)
    )
    return [Waiting(name, " / ".join(filter(None, (color, size))), count) for name, color, size, count in rows]


async def collect(session: AsyncSession, now: datetime | None = None) -> Dashboard:
    now = now or datetime.now(UTC)
    sold = await _sold(session, now)
    return Dashboard(
        sales=await _sales(session, now),
        todo=await _todo(session),
        top=sold[:5],
        restock=[s for s in sold if s.stock * SALES_DAYS < s.sold * RESTOCK_DAYS][:10],
        waiting=await _waiting(session),
    )


def setup_checks() -> list[Check]:
    """Чи все підключено. Показуємо лише «є / немає», самі ключі — ніколи."""
    s = settings
    if s.payment_provider == "liqpay":
        payment = Check("Онлайн-оплата", bool(s.liqpay_public_key and s.liqpay_private_key),
                        "впишіть LIQPAY_PUBLIC_KEY і LIQPAY_PRIVATE_KEY")
    else:
        payment = Check("Онлайн-оплата", bool(s.mono_token), "впишіть MONO_TOKEN з кабінету monobank")
    checks = [
        payment,
        Check("Листи покупцям", bool(s.smtp_host), "впишіть SMTP_HOST, SMTP_USER і SMTP_PASSWORD"),
        Check("Сповіщення вам у Telegram", bool(s.telegram_bot_token and s.telegram_chat_id),
              "впишіть TELEGRAM_BOT_TOKEN і TELEGRAM_CHAT_ID"),
        Check("Адреса сайту", s.site_url.startswith("https://") and "localhost" not in s.site_url,
              "впишіть SITE_URL з https:// — інакше посилання в листах не працюватимуть"),
    ]
    if s.backups_dir:
        checks.append(Check("Копії бази поза сервером", backups.leaves_server(),
                            "потрібні Telegram і BACKUP_PASSWORD — тоді зашифрована копія щодня йде в чат"))
    return checks
