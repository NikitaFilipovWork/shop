"""Админка магазина (SQLAdmin) по адресу /admin.

Вход — по логину и паролю из настроек (ADMIN_USERNAME / ADMIN_PASSWORD в .env).
Если пароль не задан, войти нельзя.
"""

import base64
import secrets
from pathlib import Path

from sqladmin import Admin, BaseView, ModelView, expose
from sqladmin.authentication import AuthenticationBackend
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from starlette.datastructures import UploadFile as StarletteUploadFile
from starlette.requests import Request
from starlette.responses import RedirectResponse
from wtforms import SelectField

from markupsafe import Markup

from app import media, photos, publish
from app.config import settings
from app.db import SessionLocal
from app.models import Category, Order, Payment, Product, ProductImage, Variant
from app.models.orders import ORDER_STATUS_LABELS
from app.models.payments import PAYMENT_STATUS_LABELS
from app.stock_import.parser import ImportFormatError, parse, read_rows
from app.stock_import.service import import_stock


class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        username = str(form.get("username", ""))
        password = str(form.get("password", ""))
        if not settings.admin_password:
            return False
        ok_user = secrets.compare_digest(username, settings.admin_username)
        ok_pass = secrets.compare_digest(password, settings.admin_password)
        if ok_user and ok_pass:
            request.session.update({"admin": username})
            return True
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
    column_list = [Category.id, Category.name, Category.slug, Category.sort_order]
    column_sortable_list = [Category.name, Category.sort_order]
    column_default_sort = [(Category.sort_order, False)]
    form_columns = [Category.name, Category.slug, Category.parent_id, Category.sort_order]
    column_labels = {
        Category.name: "Назва",
        Category.slug: "Адреса (slug)",
        Category.parent_id: "Батьківська категорія (ID)",
        Category.sort_order: "Порядок",
    }


def _photos_link(product: Product, _attr=None) -> Markup:
    # Колонку «Фото» показуємо на місці поля photo_search_at: фото — окрема сторінка.
    return Markup('<a href="/admin/product-photos/{}">Фото товару</a>').format(product.id)


class ProductAdmin(ModelView, model=Product):
    name = "Товар"
    name_plural = "Товари"
    icon = "fa-solid fa-bag-shopping"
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


def _status_label(model, _attr) -> str:
    return ORDER_STATUS_LABELS.get(model.status, model.status)


def _delivery_label(model, _attr) -> str:
    if model.delivery_method == "pickup":
        return "Самовивіз"
    return f"Нова Пошта: {model.np_city_name}, {model.np_warehouse_name}"


class OrderAdmin(ModelView, model=Order):
    """Замовлення створюють покупці на сайті. Тут — перегляд і зміна статусу.
    Створювати й видаляти замовлення в адмінці не можна, щоб випадково не втратити оплачене."""

    name = "Замовлення"
    name_plural = "Замовлення"
    icon = "fa-solid fa-receipt"
    can_create = False
    can_delete = False
    column_list = [
        Order.number,
        Order.created_at,
        Order.customer_name,
        Order.customer_phone,
        Order.total,
        Order.status,
        Order.delivery_method,
    ]
    column_searchable_list = [Order.number, Order.customer_name, Order.customer_phone]
    column_sortable_list = [Order.created_at, Order.total, Order.status]
    column_default_sort = [(Order.id, True)]
    column_details_list = [
        Order.number,
        Order.created_at,
        Order.status,
        Order.paid_at,
        Order.payments,
        Order.customer_name,
        Order.customer_phone,
        Order.customer_email,
        Order.delivery_method,
        Order.items,
        Order.total,
        Order.comment,
        Order.manager_note,
    ]
    column_formatters = {Order.status: _status_label, Order.delivery_method: _delivery_label}
    column_formatters_detail = {Order.status: _status_label, Order.delivery_method: _delivery_label}
    form_columns = [Order.status, Order.manager_note]
    form_overrides = {"status": SelectField}
    form_args = {"status": {"choices": [(k.value, v) for k, v in ORDER_STATUS_LABELS.items()], "label": "Статус"}}
    column_labels = {
        Order.number: "Номер",
        Order.created_at: "Створено",
        Order.status: "Статус",
        Order.paid_at: "Оплачено о",
        Order.payments: "Спроби оплати",
        Order.customer_name: "Покупець",
        Order.customer_phone: "Телефон",
        Order.customer_email: "Email",
        Order.delivery_method: "Доставка",
        Order.items: "Товари",
        Order.total: "Сума, грн",
        Order.comment: "Коментар покупця",
        Order.manager_note: "Нотатка менеджера (ТТН тощо)",
    }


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


def setup_admin(app) -> Admin:
    admin = Admin(
        app,
        session_maker=SessionLocal,
        title="Адмінка",
        authentication_backend=AdminAuth(secret_key=settings.secret_key),
        templates_dir=str(Path(__file__).parent / "templates"),
    )
    for view in (OrderAdmin, PaymentAdmin, ProductAdmin, VariantAdmin, CategoryAdmin, ProductImageAdmin):
        admin.add_view(view)
    admin.add_view(StockImportView)
    admin.add_view(PublishView)
    admin.add_view(VivatPhotosView)
    admin.add_view(ProductPhotosView)
    return admin
