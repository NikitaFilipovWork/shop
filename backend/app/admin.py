"""Админка магазина (SQLAdmin) по адресу /admin.

Вход — по логину и паролю из настроек (ADMIN_USERNAME / ADMIN_PASSWORD в .env).
Если пароль не задан, войти нельзя.
"""

import asyncio
import base64
import secrets
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from markupsafe import Markup
from sqladmin import Admin, BaseView, ModelValidationError, ModelView, action, expose
from sqladmin.authentication import AuthenticationBackend, login_required
from sqlalchemy import func, select, update
from sqlalchemy.orm import selectinload
from starlette.datastructures import UploadFile as StarletteUploadFile
from starlette.requests import Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response
from wtforms import SelectField

from app import dashboard, mail, media, notifications, photos, publish, ratelimit, telegram
from app.config import Settings, settings
from app.db import SessionLocal
from app.models import Category, Order, OrderItem, OrderStatus, Payment, Product, ProductImage, StockAlert, Variant
from app.models.orders import ORDER_STATUS_LABELS, PAYMENT_METHOD_LABELS, status_label
from app.models.payments import PAYMENT_STATUS_LABELS
from app.services import stock
from app.stock_import.parser import ImportFormatError, parse, read_rows
from app.stock_import.service import import_stock


class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool | Response:
        ip = ratelimit.client_ip(request)
        if ratelimit.admin_login.blocked(ip):
            return PlainTextResponse("Забагато спроб входу. Зачекайте 15 хвилин і спробуйте знову.", status_code=429)
        form = await request.form()
        username = str(form.get("username", ""))
        password = str(form.get("password", ""))
        if not settings.admin_password:
            return False
        # Порівнюємо байти: рядки з кирилицею (забули перемкнути розкладку) compare_digest не приймає.
        ok_user = secrets.compare_digest(username.encode(), settings.admin_username.encode())
        ok_pass = secrets.compare_digest(password.encode(), settings.admin_password.encode())
        if ok_user and ok_pass:
            request.session.update({"admin": username})
            return True
        ratelimit.admin_login.hit(ip)
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        return "admin" in request.session


class CategoryAdmin(ModelView, model=Category):
    name = "Категорія"
    name_plural = "Категорії"
    icon = "fa-solid fa-folder"
    column_list = [Category.id, Category.name, Category.parent, Category.slug, Category.sort_order]
    column_sortable_list = [Category.name, Category.sort_order]
    column_default_sort = [(Category.sort_order, False)]
    form_columns = [Category.name, Category.slug, Category.parent, Category.sort_order]
    column_labels = {
        Category.name: "Назва",
        Category.slug: "Адреса (slug)",
        Category.parent: "Входить у категорію",
        Category.sort_order: "Порядок",
    }


def _photos_link(product: Product, _attr=None) -> Markup:
    # Колонку «Фото» показуємо на місці поля photo_search_at: фото — окрема сторінка.
    return Markup('<a href="/admin/product-photos/{}">Фото товару</a>').format(product.id)


class ChoiceFilter:
    """Фільтр у бічній панелі списку: кілька готових варіантів з українськими назвами.
    choices: значення в адресі → (підпис, умова SQL)."""

    has_operator = False
    template = "sqladmin/filters/lookup_filter.html"

    def __init__(self, title: str, parameter_name: str, choices: dict):
        self.title = title
        self.parameter_name = parameter_name
        self.choices = choices

    async def lookups(self, request, model, run_query) -> list[tuple[str, str]]:
        return [(key, label) for key, (label, _cond) in self.choices.items()]

    async def get_filtered_query(self, query, value, model):
        if value in self.choices:
            return query.where(self.choices[value][1])
        return query


def _pks(request: Request) -> list[int]:
    return [int(pk) for pk in request.query_params.get("pks", "").split(",") if pk.strip().isdigit()]


def _back(request: Request, identity: str) -> RedirectResponse:
    """Назад до списку (з тими ж фільтрами), але лише на нашу ж адмінку."""
    back = request.headers.get("referer", "")
    listing = str(request.url_for("admin:list", identity=identity))
    return RedirectResponse(back if back.startswith(listing) else listing, status_code=303)


async def _bulk(view, request: Request, **values) -> RedirectResponse:
    """Змінити поля всіх позначених рядків і повернутися до списку."""
    ids = _pks(request)
    if ids:
        async with view.session_maker() as session:
            await session.execute(update(view.model).where(view.model.id.in_(ids)).values(**values))
            await session.commit()
    return _back(request, view.identity)


class ProductAdmin(ModelView, model=Product):
    name = "Товар"
    name_plural = "Товари"
    icon = "fa-solid fa-bag-shopping"
    list_template = "product_list.html"  # кнопка «Показати всі на сайті»
    column_list = [
        Product.id,
        Product.name,
        Product.category,
        Product.brand,
        Product.photo_search_at,
        Product.is_published,
        Product.is_featured,
    ]
    column_searchable_list = [Product.name, Product.slug, Product.brand]
    column_sortable_list = [Product.id, Product.name, Product.is_published, Product.is_featured]
    column_default_sort = [(Product.id, True)]
    page_size = 50
    page_size_options = [50, 100, 200]
    # Після імпорту: «Приховані» + «Без категорії» → позначити → «Категорія…» з публікацією.
    column_filters = [
        ChoiceFilter(
            "Продавати на сайті",
            "is_published",
            {"true": ("Так", Product.is_published.is_(True)), "false": ("Ні (приховані)", Product.is_published.is_(False))},
        ),
        ChoiceFilter(
            "Категорія",
            "category",
            {"none": ("Без категорії", Product.category_id.is_(None)), "set": ("З категорією", Product.category_id.is_not(None))},
        ),
        ChoiceFilter(
            "Фото",
            "photos",
            {"none": ("Без фото", ~Product.images.any()), "has": ("З фото", Product.images.any())},
        ),
        ChoiceFilter(
            "Наявність",
            "stock",
            {
                "in": ("Є в наявності", Product.variants.any(Variant.stock > 0)),
                "out": ("Немає", ~Product.variants.any(Variant.stock > 0)),
            },
        ),
    ]
    form_columns = [
        Product.name,
        Product.slug,
        Product.category,
        Product.brand,
        Product.description,
        Product.video_url,
        Product.is_published,
        Product.is_featured,
    ]
    column_details_exclude_list = [Product.name_search, Product.images, Product.specs, Product.vivat_info_at]
    column_formatters = {Product.photo_search_at: _photos_link}
    column_formatters_detail = {Product.photo_search_at: _photos_link}
    column_labels = {
        Product.name: "Назва",
        Product.slug: "Адреса (slug)",
        Product.category: "Категорія",
        Product.brand: "Бренд",
        Product.description: "Опис",
        Product.is_published: "Продавати на сайті",
        Product.is_featured: "На головній",
        Product.variants: "Варіанти",
        Product.images: "Фото",
        Product.photo_search_at: "Фото",
        Product.video_url: "Відео (посилання на YouTube)",
        Product.vivat_url: "Сторінка на Vivat",
        Product.torgsoft_model_id: "Код моделі Торгсофт",
        Product.created_at: "Створено",
        Product.updated_at: "Змінено",
    }

    # Масові дії: позначити товари галочками → «Дії».
    # POST: зміни лише кнопкою в адмінці, не чужим посиланням (захист від CSRF).
    @action("publish", "Показати на сайті", method="POST")
    async def publish(self, request: Request):
        return await _bulk(self, request, is_published=True)

    @action("unpublish", "Сховати з сайту", method="POST")
    async def unpublish(self, request: Request):
        return await _bulk(self, request, is_published=False)

    @action("feature", "Показати на головній", method="POST")
    async def feature(self, request: Request):
        return await _bulk(self, request, is_featured=True)

    @action("unfeature", "Прибрати з головної", method="POST")
    async def unfeature(self, request: Request):
        return await _bulk(self, request, is_featured=False)

    @action("set-category", "Категорія…", add_in_detail=False)
    async def set_category(self, request: Request):
        pks = ",".join(map(str, _pks(request)))
        return RedirectResponse(f"{request.url_for('admin:view-set_category')}?pks={pks}", status_code=303)


class VariantAdmin(ModelView, model=Variant):
    name = "Варіант"
    name_plural = "Варіанти (ціни й залишки)"
    icon = "fa-solid fa-palette"
    column_list = [
        Variant.id,
        Variant.product,
        Variant.color,
        Variant.size,
        Variant.price,
        Variant.old_price,
        Variant.stock,
        Variant.sku,
    ]
    column_searchable_list = [Variant.sku, Variant.barcode, Variant.color]
    column_sortable_list = [Variant.id, Variant.price, Variant.stock]
    form_columns = [
        Variant.product,
        Variant.color,
        Variant.color_hex,
        Variant.size,
        Variant.price,
        Variant.old_price,
        Variant.stock,
        Variant.sku,
        Variant.barcode,
    ]
    column_labels = {
        Variant.product: "Товар",
        Variant.color: "Колір",
        Variant.color_hex: "Колір (HEX, напр. #4C5BD4)",
        Variant.size: "Розмір / об'єм",
        Variant.price: "Ціна, грн",
        Variant.old_price: "Стара ціна, грн",
        Variant.stock: "Залишок",
        Variant.sku: "Артикул",
        Variant.barcode: "Штрихкод",
        Variant.torgsoft_id: "Код Торгсофт (GoodID)",
    }


class ProductImageAdmin(ModelView, model=ProductImage):
    name = "Фото"
    name_plural = "Фото товарів"
    icon = "fa-solid fa-image"
    column_list = [ProductImage.id, ProductImage.product, ProductImage.url, ProductImage.sort_order]
    form_columns = [ProductImage.product, ProductImage.url, ProductImage.sort_order]
    column_labels = {
        ProductImage.product: "Товар",
        ProductImage.url: "Посилання на фото",
        ProductImage.sort_order: "Порядок",
    }


KYIV = ZoneInfo("Europe/Kyiv")
STATUS_COLORS = {
    OrderStatus.new: "secondary",
    OrderStatus.paid: "green",
    OrderStatus.processing: "blue",
    OrderStatus.shipped: "purple",
    OrderStatus.completed: "teal",
    OrderStatus.cancelled: "red",
}


def _kyiv_time(model, attr) -> str:
    value = getattr(model, attr if isinstance(attr, str) else attr.key, None)
    if value is None:
        return ""
    if value.tzinfo is None:  # SQLite у тестах віддає час без поясу; у базі завжди UTC
        value = value.replace(tzinfo=UTC)
    return value.astimezone(KYIV).strftime("%d.%m.%Y %H:%M")


def _status_label(model, _attr) -> Markup:
    label = status_label(model.status, model.delivery_method, model.payment_method)
    color = STATUS_COLORS.get(model.status, "secondary")
    return Markup('<span class="badge bg-{} text-{}-fg">{}</span>').format(color, color, label)


def _method_label(model, _attr) -> str:
    return PAYMENT_METHOD_LABELS.get(model.payment_method, model.payment_method)


def _delivery_label(model, _attr) -> str:
    return model.delivery_text


class OrderAdmin(ModelView, model=Order):
    """Замовлення створюють покупці на сайті. Тут — перегляд і зміна статусу.
    Створювати й видаляти замовлення в адмінці не можна, щоб випадково не втратити оплачене."""

    name = "Замовлення"
    name_plural = "Замовлення"
    icon = "fa-solid fa-receipt"
    can_create = False
    can_delete = False
    page_size = 50
    page_size_options = [50, 100, 200]
    column_list = [
        Order.number,
        Order.created_at,
        Order.status,
        Order.total,
        Order.payment_method,
        Order.customer_name,
        Order.customer_phone,
        Order.delivery_method,
        Order.in_torgsoft,
    ]
    column_searchable_list = [Order.number, Order.customer_name, Order.customer_phone]
    column_sortable_list = [Order.created_at, Order.total, Order.status]
    column_default_sort = [(Order.id, True)]
    column_details_list = [
        Order.number,
        Order.created_at,
        Order.status,
        Order.payment_method,
        Order.paid_at,
        Order.payments,
        Order.customer_name,
        Order.customer_phone,
        Order.customer_email,
        Order.delivery_method,
        Order.items,
        Order.total,
        Order.comment,
        Order.np_ttn,
        Order.in_torgsoft,
        Order.manager_note,
    ]
    column_filters = [
        ChoiceFilter("Статус", "status", {k.value: (v, Order.status == k.value) for k, v in ORDER_STATUS_LABELS.items()}),
        ChoiceFilter(
            "Спосіб оплати",
            "payment",
            {k.value: (v, Order.payment_method == k.value) for k, v in PAYMENT_METHOD_LABELS.items()},
        ),
        ChoiceFilter(
            "Доставка",
            "delivery",
            {"nova_poshta": ("Нова Пошта", Order.delivery_method == "nova_poshta"), "pickup": ("Самовивіз", Order.delivery_method == "pickup")},
        ),
        ChoiceFilter(
            "Торгсофт",
            "torgsoft",
            {
                "no": ("Ще не проведено", dashboard.NOT_IN_TORGSOFT),
                "yes": ("Проведено", Order.in_torgsoft.is_(True)),
            },
        ),
        ChoiceFilter("ТТН", "ttn", {"none": ("Відправлено без ТТН", dashboard.NO_TTN)}),
    ]
    column_formatters = {
        Order.payment_method: _method_label,
        Order.status: _status_label,
        Order.delivery_method: _delivery_label,
        Order.created_at: _kyiv_time,
    }
    column_formatters_detail = {
        Order.payment_method: _method_label,
        Order.status: _status_label,
        Order.delivery_method: _delivery_label,
        Order.created_at: _kyiv_time,
        Order.paid_at: _kyiv_time,
    }
    form_columns = [Order.status, Order.np_ttn, Order.in_torgsoft, Order.manager_note]
    form_overrides = {"status": SelectField}
    form_args = {
        "status": {
            "choices": [
                (k.value, "Відправлено / готове до видачі" if k == OrderStatus.shipped else v)
                for k, v in ORDER_STATUS_LABELS.items()
            ],
            "label": "Статус",
        },
        # Можна вставити з пробілами («20 4500 1234 5678»): зайве прибираємо в on_model_change.
    }
    column_labels = {
        Order.number: "Номер",
        Order.created_at: "Створено",
        Order.status: "Статус",
        Order.payment_method: "Спосіб оплати",
        Order.paid_at: "Оплачено о",
        Order.payments: "Спроби оплати",
        Order.customer_name: "Покупець",
        Order.customer_phone: "Телефон",
        Order.customer_email: "Email",
        Order.delivery_method: "Доставка",
        Order.items: "Товари",
        Order.total: "Сума, грн",
        Order.comment: "Коментар покупця",
        Order.np_ttn: "ТТН Нової Пошти (покупець побачить її на сайті)",
        Order.manager_note: "Нотатка менеджера (бачите лише ви)",
        Order.in_torgsoft: "Проведено в Торгсофті",
    }

    # Поки замовлення не позначене, імпорт залишків сам віднімає його товари від числа у файлі.
    @action("torgsoft-done", "Проведено в Торгсофті", method="POST")
    async def torgsoft_done(self, request: Request):
        return await _bulk(self, request, in_torgsoft=True)

    @action("torgsoft-undo", "Ще не проведено в Торгсофті", method="POST")
    async def torgsoft_undo(self, request: Request):
        return await _bulk(self, request, in_torgsoft=False)

    async def on_model_change(self, data: dict, model: Order, is_created: bool, request: Request, session=None) -> None:
        ttn = "".join(ch for ch in str(data.get("np_ttn") or "") if ch.isdigit())
        if len(ttn) > 20:
            raise ModelValidationError(np_ttn="ТТН Нової Пошти — 14 цифр (для міжнародних — до 20)")
        data["np_ttn"] = ttn or None
        new = data.get("status")
        # Лист покупцю — лише в момент зміни статусу (після збереження).
        request.state.new_status = new if new != model.status else None
        request.state.new_ttn = bool(data["np_ttn"]) and data["np_ttn"] != model.np_ttn
        if session is not None and new is not None and new != model.status:
            await self._change_status(session, model, new, data)

    async def _change_status(self, session, order: Order, new: str, data: dict) -> None:
        """Залишок рухаємо лише на переході статусу, щоб не порахувати двічі."""
        if new == OrderStatus.new and order.paid_at is not None:
            # Форму відкрили, поки замовлення було новим, а покупець тим часом заплатив.
            raise ModelValidationError(status="Замовлення вже оплачено. Оновіть сторінку й змініть статус ще раз")
        items = list(await session.scalars(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id)))
        if new == OrderStatus.cancelled:
            await stock.give_back(session, items)  # товар повертається в залишок
            return
        notes = []
        # При оплаті при отриманні гроші приходять наприкінці: «Комплектується» й «Відправлено» — ще не оплачено.
        got_money = new in (OrderStatus.paid, OrderStatus.completed) if order.is_cod else new in stock.HELD
        if got_money and order.paid_at is None:
            order.paid_at = datetime.now(UTC)
            notes.append(f"Оплату відмічено вручну {datetime.now(KYIV):%d.%m.%Y %H:%M}")
        if stock.holds(order, new) and not stock.holds(order, order.status):
            if shortages := await stock.take(session, items):
                notes.append(stock.shortage_note(shortages))
        for note in notes:
            data["manager_note"] = stock.add_note(data.get("manager_note"), note)

    async def after_model_change(self, data: dict, model: Order, is_created: bool, request: Request, session=None) -> None:
        new = getattr(request.state, "new_status", None)
        if new == OrderStatus.cancelled:
            await mail.order_cancelled(model)
        elif new == OrderStatus.shipped and model.delivery_method == "pickup":
            async with self.session_maker() as fresh:  # для листа потрібні ще й товари
                order = await fresh.get(Order, model.id, options=[selectinload(Order.items)])
                await mail.order_ready(order)
        elif model.status == OrderStatus.shipped and model.np_ttn and (new or getattr(request.state, "new_ttn", False)):
            await mail.order_shipped(model)


def _payment_status_label(model, _attr) -> str:
    return PAYMENT_STATUS_LABELS.get(model.status, model.status)


class PaymentAdmin(ModelView, model=Payment):
    """Спроби оплати (monobank або LiqPay). Лише перегляд: їх записує сайт за відповіддю платіжного сервісу."""

    name = "Оплата"
    name_plural = "Оплати"
    icon = "fa-solid fa-credit-card"
    can_create = False
    can_edit = False
    can_delete = False
    column_list = [Payment.reference, Payment.provider, Payment.created_at, Payment.order, Payment.amount, Payment.status, Payment.error]
    column_details_list = [
        Payment.reference,
        Payment.provider,
        Payment.provider_invoice_id,
        Payment.order,
        Payment.created_at,
        Payment.updated_at,
        Payment.amount,
        Payment.status,
        Payment.provider_payment_id,
        Payment.error,
        Payment.raw,
    ]
    column_searchable_list = [Payment.reference]
    column_filters = [ChoiceFilter("Повернення", "refund", {"yes": ("Треба повернути гроші", dashboard.NEEDS_REFUND)})]
    column_default_sort = [(Payment.id, True)]
    column_formatters = {Payment.status: _payment_status_label, Payment.provider: lambda m, a: m.provider_label}
    column_formatters_detail = {Payment.status: _payment_status_label, Payment.provider: lambda m, a: m.provider_label}
    column_labels = {
        Payment.reference: "Номер оплати",
        Payment.order: "Замовлення",
        Payment.created_at: "Створено",
        Payment.updated_at: "Оновлено",
        Payment.amount: "Сума, грн",
        Payment.status: "Статус",
        Payment.provider: "Сервіс",
        Payment.provider_invoice_id: "Рахунок monobank",
        Payment.provider_payment_id: "ID транзакції",
        Payment.error: "Помилка",
        Payment.raw: "Остання відповідь сервісу",
    }


class StockAlertAdmin(ModelView, model=StockAlert):
    """Хто просив повідомити про товар. Листи надсилаються самі, коли залишок стане більшим за нуль."""

    name = "Чекає на товар"
    name_plural = "Чекають на товар"
    icon = "fa-solid fa-bell"
    can_create = False
    can_edit = False
    can_view_details = False
    page_size = 50
    column_list = [StockAlert.variant, StockAlert.email, StockAlert.created_at]
    column_searchable_list = [StockAlert.email]
    column_default_sort = [(StockAlert.id, True)]
    column_formatters = {
        StockAlert.variant: lambda m, _a: f"{m.variant.product.name} — {m.variant}",
        StockAlert.created_at: _kyiv_time,
    }
    column_labels = {StockAlert.variant: "Товар", StockAlert.email: "Email", StockAlert.created_at: "Коли попросили"}

    def list_query(self, request: Request):
        return super().list_query(request).options(selectinload(StockAlert.variant).selectinload(Variant.product))


MAX_IMPORT_BYTES = 20 * 1024 * 1024
# Перевірений файл повертаємо у формі, щоб «Застосувати» працювало без повторного вибору.
MAX_EMBED_BYTES = 5 * 1024 * 1024


class StockImportView(BaseView):
    """Сторінка «Імпорт залишків»: файл з Торгсофту → залишки й ціни на сайті."""

    name = "Імпорт залишків"
    icon = "fa-solid fa-file-import"
    session_maker = SessionLocal  # у тестах підміняється, як і в інших розділах

    @expose("/import-stock", methods=["GET", "POST"])
    async def import_stock(self, request: Request):
        ctx: dict = {"report": None, "error": None, "content_b64": "", "filename": "", "zero_missing": False}
        if request.method == "POST":
            ctx.update(await self._handle(request))
        return await self.templates.TemplateResponse(request, "import_stock.html", ctx)

    async def _handle(self, request: Request) -> dict:
        form = await request.form()
        zero_missing = form.get("zero_missing") == "on"
        apply = form.get("action") == "apply"
        upload = form.get("file")
        result: dict = {"zero_missing": zero_missing}

        if isinstance(upload, StarletteUploadFile) and upload.filename:
            filename, content = upload.filename, await upload.read(MAX_IMPORT_BYTES + 1)
        elif form.get("content_b64"):
            filename = str(form.get("filename") or "file.xlsx")
            try:
                content = base64.b64decode(str(form["content_b64"]), validate=True)
            except ValueError:
                return result | {"error": "Файл пошкоджено, оберіть його ще раз"}
        else:
            return result | {"error": "Оберіть файл"}
        if len(content) > MAX_IMPORT_BYTES:
            return result | {"error": "Файл завеликий (більше 20 МБ)"}

        try:
            parsed = parse(read_rows(filename, content))
        except ImportFormatError as e:
            return result | {"error": str(e)}

        async with self.session_maker() as session:
            report = await import_stock(session, parsed, apply=apply, zero_missing=zero_missing)
        result["report"] = report
        if apply and settings.vivat_photos:
            photos.photo_job.start(self.session_maker)  # уже йде — нові товари візьме наступний запуск
            result["photo_search"] = True
        if not apply and len(content) <= MAX_EMBED_BYTES:
            result |= {"content_b64": base64.b64encode(content).decode(), "filename": filename}
        return result


class PublishView(BaseView):
    """Сторінка «Додати на сайт»: приховані товари списком, готові вже відмічені."""

    name = "Додати на сайт"
    icon = "fa-solid fa-store"
    session_maker = SessionLocal

    @expose("/publish", methods=["GET", "POST"])
    async def publish(self, request: Request):
        async with self.session_maker() as session:
            if request.method == "POST":
                form = await request.form()
                ids = [int(i) for i in form.getlist("ids") if str(i).isdecimal()]
                added = await publish.publish(session, ids)
                return RedirectResponse(str(request.url.replace(query=f"added={added}")), status_code=303)
            hidden = await publish.hidden_products(session)
        added = request.query_params.get("added", "")
        ctx = {
            "ready": [h for h in hidden if not h.problems],
            "not_ready": [h for h in hidden if h.problems],
            "added": int(added) if added.isdecimal() else None,
            "job": photos.photo_job,
        }
        return await self.templates.TemplateResponse(request, "publish.html", ctx)


class VivatPhotosView(BaseView):
    """Сторінка «Дані з Vivat»: як іде пошук і для яких товарів фото не знайшлося."""

    name = "Дані з Vivat"
    icon = "fa-solid fa-images"
    session_maker = SessionLocal

    @expose("/vivat-photos", methods=["GET", "POST"])
    async def vivat_photos(self, request: Request):
        if request.method == "POST":
            form = await request.form()
            if form.get("action") == "retry":
                photos.photo_job.start(self.session_maker, retry=True)
            return RedirectResponse(str(request.url), status_code=303)

        no_photos = ~Product.images.any()
        async with self.session_maker() as session:
            not_found = list(
                await session.scalars(
                    select(Product)
                    .where(no_photos, Product.photo_search_at.is_not(None))
                    .options(selectinload(Product.variants))
                    .order_by(Product.name)
                )
            )
            waiting = await session.scalar(
                select(func.count(Product.id)).where(Product.vivat_info_at.is_(None))
            )
        ctx = {"job": photos.photo_job, "not_found": not_found, "waiting": waiting}
        return await self.templates.TemplateResponse(request, "vivat_photos.html", ctx)


class ProductPhotosView(BaseView):
    """Фото одного товару: завантажити з комп'ютера, змінити порядок, видалити.
    Відкривається з товару («Фото: … — змінити») або зі сторінки «Фото з Vivat»."""

    name = "Фото товару"
    session_maker = SessionLocal

    def is_visible(self, request: Request) -> bool:  # у меню не показуємо: сторінка для конкретного товару
        return False

    @expose("/product-photos/{product_id}", methods=["GET", "POST"])
    async def product_photos(self, request: Request):
        product_id = int(request.path_params["product_id"])
        errors: list[str] = []
        async with self.session_maker() as session:
            product = await session.scalar(
                select(Product)
                .where(Product.id == product_id)
                .options(selectinload(Product.images), selectinload(Product.variants))
            )
            if product is None:
                return RedirectResponse(str(request.url_for("admin:list", identity="product")), status_code=303)
            if request.method == "POST":
                errors = await self._change(request, session, product)
                if not errors:
                    return RedirectResponse(str(request.url), status_code=303)
                await session.refresh(product, ["images"])
            ctx = {"product": product, "errors": errors, "variants": {v.id: str(v) for v in product.variants}}
            return await self.templates.TemplateResponse(request, "product_photos.html", ctx)

    async def _change(self, request: Request, session, product: Product) -> list[str]:
        form = await request.form()
        action = form.get("action")
        images = list(product.images)
        errors: list[str] = []

        if action == "upload":
            variant_ids = {v.id for v in product.variants}
            raw = str(form.get("variant_id") or "")
            variant_id = int(raw) if raw.isdigit() and int(raw) in variant_ids else None
            uploads = [f for f in form.getlist("files") if isinstance(f, StarletteUploadFile) and f.filename]
            if not uploads:
                return ["Оберіть фото"]
            for upload in uploads:
                try:
                    url = media.save_image(product.id, await upload.read(media.MAX_IMAGE_BYTES + 1))
                except ValueError as e:
                    errors.append(f"«{upload.filename}»: {e}")
                    continue
                images.append(ProductImage(product_id=product.id, variant_id=variant_id, url=url))
                session.add(images[-1])
        else:
            raw = str(form.get("image_id") or "")
            image = next((i for i in images if str(i.id) == raw), None)
            if image is None:
                return ["Фото не знайдено — можливо, його вже видалили"]
            index = images.index(image)
            if action == "delete":
                images.remove(image)
                await session.delete(image)
                media.delete_image(image.url)
            elif action == "up" and index > 0:
                images[index - 1], images[index] = images[index], images[index - 1]
            elif action == "down" and index < len(images) - 1:
                images[index + 1], images[index] = images[index], images[index + 1]

        for order, image in enumerate(images):  # перше фото — головне на сайті
            image.sort_order = order
        await session.commit()
        return errors


class SetCategoryView(BaseView):
    """Масово призначити категорію позначеним товарам (і одразу показати їх на сайті)."""

    name = "Категорія для товарів"
    session_maker = SessionLocal

    def is_visible(self, request: Request) -> bool:
        return False

    @expose("/set-category", methods=["GET", "POST"])
    async def set_category(self, request: Request):
        if request.method == "POST":
            form = await request.form()
            ids = [int(pk) for pk in str(form.get("pks", "")).split(",") if pk.strip().isdigit()]
            raw = str(form.get("category_id") or "")
            values: dict = {"category_id": int(raw) if raw.isdigit() else None}
            if form.get("publish") == "on":
                values["is_published"] = True
            if ids:
                async with self.session_maker() as session:
                    await session.execute(update(Product).where(Product.id.in_(ids)).values(**values))
                    await session.commit()
            return RedirectResponse(str(request.url_for("admin:list", identity="product")), status_code=303)

        ids = _pks(request)
        async with self.session_maker() as session:
            categories = list(await session.scalars(select(Category).order_by(Category.sort_order, Category.name)))
            names = list(await session.scalars(select(Product.name).where(Product.id.in_(ids)).order_by(Product.name)))
        ctx = {"pks": ",".join(map(str, ids)), "categories": categories, "names": names, "count": _count_label(len(names))}
        return await self.templates.TemplateResponse(request, "set_category.html", ctx)


class PublishAllView(BaseView):
    """Однією кнопкою показати на сайті всі приховані товари (після імпорту вони приховані)."""

    name = "Показати всі товари"
    session_maker = SessionLocal

    def is_visible(self, request: Request) -> bool:  # кнопка є у списку товарів і після імпорту
        return False

    @expose("/publish-all", methods=["GET", "POST"])
    async def publish_all(self, request: Request):
        done = None
        async with self.session_maker() as session:
            if request.method == "POST":
                result = await session.execute(
                    update(Product).where(Product.is_published.is_(False)).values(is_published=True)
                )
                await session.commit()
                done = _count_label(result.rowcount)

            async def count(*conditions) -> int:
                return await session.scalar(select(func.count()).select_from(Product).where(*conditions)) or 0

            hidden = await count(Product.is_published.is_(False))
            ctx = {
                "done": done,
                "hidden": hidden,
                "hidden_label": _count_label(hidden),
                "no_category": await count(Product.category_id.is_(None)),
                "no_photo": await count(~Product.images.any()),
                "no_stock": await count(~Product.variants.any(Variant.stock > 0)),
                "products_url": str(request.url_for("admin:list", identity="product")),
            }
        return await self.templates.TemplateResponse(request, "publish_all.html", ctx)


def _count_label(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        word = "товар"
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        word = "товари"
    else:
        word = "товарів"
    return f"{n} {word}"


def _ukrainian():
    """Український переклад кнопок SQLAdmin: у пакеті його немає, тож підключаємо свій каталог."""
    from io import BytesIO

    from babel.messages.mofile import write_mo
    from babel.messages.pofile import read_po
    from babel.support import Translations
    from sqladmin import i18n

    po = Path(__file__).parent / "translations" / "admin_uk.po"
    with po.open("rb") as f:
        catalog = read_po(f, locale="uk")
    mo = BytesIO()
    write_mo(mo, catalog)
    mo.seek(0)
    i18n.translations["uk"] = Translations(mo, domain="admin")
    if "uk" not in i18n.SUPPORTED_LOCALES:
        i18n.SUPPORTED_LOCALES.append("uk")
    # Мова адмінки завжди українська: не залежить від налаштувань браузера.
    return i18n.I18nConfig(default_locale="uk", language_cookie_name=None, language_header_name=None)


def session_cookie_options(s: Settings) -> dict:
    """Cookie входу в адмінку: на справжньому сайті — лише через https, живе 12 годин."""
    return {"https_only": s.environment == "production", "same_site": "lax", "max_age": 12 * 60 * 60}


async def _dashboard_page(templates, request: Request, session_maker, sent: list[str] | None = None):
    async with session_maker() as session:
        data = await dashboard.collect(session)
    ctx = {"data": data, "checks": dashboard.setup_checks(), "money": notifications.money, "sent": sent}
    return await templates.TemplateResponse(request, "dashboard.html", ctx)


class HomeView(BaseView):
    """Пункт меню «Головна» і кнопка «перевірити сповіщення» на головній."""

    name = "Головна"
    icon = "fa-solid fa-house"
    session_maker = SessionLocal

    @expose("/home", methods=["GET", "POST"], identity="home")
    async def home(self, request: Request):
        if request.method == "GET":
            return RedirectResponse(request.url_for("admin:index"), status_code=303)
        text = f"Пробне повідомлення з адмінки «{settings.shop_name}»: сповіщення працюють."
        sent = []
        to = settings.smtp_user or settings.smtp_from
        if not settings.smtp_host:
            sent.append("Лист: пошту ще не налаштовано")
        elif await asyncio.to_thread(mail.send, to, "Перевірка пошти магазину", text):
            sent.append(f"Лист: надіслано на {to}")
        else:
            sent.append("Лист: не вдалося надіслати — перевірте SMTP_HOST, SMTP_PORT, SMTP_USER і SMTP_PASSWORD")
        if not (settings.telegram_bot_token and settings.telegram_chat_id):
            sent.append("Telegram: ще не налаштовано")
        elif await telegram.notify(text):
            sent.append("Telegram: надіслано")
        else:
            sent.append("Telegram: не вдалося — перевірте токен, номер чату і чи додано бота в групу")
        return await _dashboard_page(self.templates, request, self.session_maker, sent)


class ShopAdmin(Admin):
    @login_required
    async def index(self, request: Request):
        return await _dashboard_page(self.templates, request, self.session_maker)


def setup_admin(app) -> Admin:
    admin = ShopAdmin(
        app,
        session_maker=SessionLocal,
        title="Адмінка",
        i18n_config=_ukrainian(),
        authentication_backend=AdminAuth(secret_key=settings.secret_key, **session_cookie_options(settings)),
        templates_dir=str(Path(__file__).parent / "templates"),
    )
    admin.add_view(HomeView)
    for view in (OrderAdmin, PaymentAdmin, ProductAdmin, VariantAdmin, CategoryAdmin, ProductImageAdmin, StockAlertAdmin):
        admin.add_view(view)
    admin.add_view(StockImportView)
    admin.add_view(PublishView)
    admin.add_view(VivatPhotosView)
    admin.add_view(ProductPhotosView)
    admin.add_view(SetCategoryView)
    admin.add_view(PublishAllView)
    return admin
