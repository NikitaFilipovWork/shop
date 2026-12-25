"""Щоденні сторінки адмінки: замовлення по кроках і товари, де ціна, залишок і фото — в одному місці.

Технічні таблиці SQLAdmin (app/admin.py) лишаються для рідкісних випадків, але в меню їх немає.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from sqladmin import BaseView, expose
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette.datastructures import FormData
from starlette.datastructures import UploadFile as StarletteUploadFile
from starlette.requests import Request
from starlette.responses import RedirectResponse

from app import dashboard, media, publish, spin
from app.config import settings
from app.db import SessionLocal
from app.models import Category, Order, OrderStatus, Product, ProductImage, Variant
from app.models.orders import ORDER_STATUS_LABELS, PAYMENT_METHOD_LABELS, status_label
from app.models.payments import PAYMENT_STATUS_LABELS
from app.notifications import money
from app.services import stock
from app.services.order_changes import KYIV, ChangeError, clean_ttn, move, write_to_customer
from app.text import slugify

PER_PAGE = 50
STATUS_COLORS = {
    OrderStatus.new: "orange",
    OrderStatus.paid: "green",
    OrderStatus.processing: "blue",
    OrderStatus.shipped: "purple",
    OrderStatus.completed: "teal",
    OrderStatus.cancelled: "secondary",
}


def kyiv(value: datetime | None) -> str:
    if value is None:
        return ""
    if value.tzinfo is None:  # SQLite у тестах віддає час без поясу; у базі завжди UTC
        value = value.replace(tzinfo=UTC)
    return value.astimezone(KYIV).strftime("%d.%m.%Y %H:%M")


def _ids(form: FormData) -> list[int]:
    return [int(i) for i in form.getlist("ids") if str(i).isdecimal()]


def _number(raw, default: int = 1) -> int:
    return int(raw) if str(raw or "").isdecimal() and len(str(raw)) < 9 else default


def _notice(request: Request, ok: str = "", errors: list[str] | None = None) -> None:
    """Повідомлення для наступної сторінки. Живе в cookie, тож лише кілька коротких рядків."""
    errors = errors or []
    short = [e[:120] for e in errors[:3]]
    if len(errors) > 3:
        short.append(f"…і ще {len(errors) - 3}")
    request.session["notice"] = {"ok": ok, "errors": short}


def _go(request: Request, name: str, query: str = "", **params) -> RedirectResponse:
    return RedirectResponse(str(request.url_for(f"admin:view-{name}", **params).replace(query=query)), status_code=303)


def _pages(request: Request, page: int, total: int) -> dict:
    last = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    link = lambda n: "?" + str(request.url.include_query_params(page=n).query)  # noqa: E731
    return {"page": page, "last": last, "prev": link(page - 1) if page > 1 else None, "next": link(page + 1) if page < last else None}


class ShopView(BaseView):
    session_maker = SessionLocal  # у тестах підміняється, як і в інших розділах

    async def render(self, request: Request, template: str, ctx: dict):
        shared = {"notice": request.session.pop("notice", None), "money": money, "kyiv": kyiv, "status_label": status_label,
                  "colors": STATUS_COLORS, "methods": PAYMENT_METHOD_LABELS}
        return await self.templates.TemplateResponse(request, template, shared | ctx)


# ---------- Замовлення ----------

ACTIVE = Order.status.in_((OrderStatus.new, OrderStatus.paid, OrderStatus.processing, OrderStatus.shipped))
# ключ → (назва, умова). Перші — вкладки; решта з'являються, лише коли там щось є.
STAGES = {
    "active": ("У роботі", ACTIVE),
    "new": ("Нові", Order.status == OrderStatus.new),
    "pack": ("Зібрати", Order.status == OrderStatus.paid),
    "send": ("Відправити / видати", Order.status == OrderStatus.processing),
    "way": ("У дорозі / чекають", Order.status == OrderStatus.shipped),
    "done": ("Виконані", Order.status == OrderStatus.completed),
    "cancelled": ("Скасовані", Order.status == OrderStatus.cancelled),
    "all": ("Усі", Order.id > 0),
}
EXTRA_STAGES = {
    "confirm": ("Зателефонувати й підтвердити", dashboard.TO_CONFIRM),
    "unpaid": ("Не оплатили онлайн", dashboard.UNPAID),
    "no_ttn": ("Відправлено без ТТН", dashboard.NO_TTN),
    "torgsoft": ("Провести в Торгсофті", dashboard.NOT_IN_TORGSOFT),
}


@dataclass
class Step:
    to: str
    label: str
    hint: str = ""
    ttn: bool = False


def next_step(order: Order) -> Step | None:
    """Одна головна кнопка: що робити із замовленням далі."""
    pickup = order.delivery_method == "pickup"
    match order.status:
        case OrderStatus.new if order.is_cod:
            return Step(OrderStatus.processing, "Покупець підтвердив — збираємо", "Зателефонуйте покупцю й уточніть замовлення.")
        case OrderStatus.new:
            return Step(OrderStatus.paid, "Гроші отримано — відмітити оплату",
                        "Чекаємо на оплату карткою: коли покупець заплатить, статус зміниться сам. Кнопка — якщо заплатили інакше.")
        case OrderStatus.paid:
            return Step(OrderStatus.processing, "Почати збирати", "Гроші отримано.")
        case OrderStatus.processing if pickup:
            return Step(OrderStatus.shipped, "Готове до видачі", "Покупець отримає лист, що можна забирати.")
        case OrderStatus.processing:
            return Step(OrderStatus.shipped, "Відправлено", "Впишіть ТТН — покупець отримає її листом і побачить на сайті.", ttn=True)
        case OrderStatus.shipped if order.is_cod:
            return Step(OrderStatus.completed, "Віддано, гроші отримано")
        case OrderStatus.shipped:
            return Step(OrderStatus.completed, "Покупець отримав")
    return None


def _order_search(q: str):
    options = [Order.number.contains(q.lstrip("№"), autoescape=True), Order.customer_name.icontains(q, autoescape=True)]
    digits = "".join(ch for ch in q if ch.isdigit())
    if len(digits) >= 4:
        options += [Order.customer_phone.contains(digits.removeprefix("38").removeprefix("0")), Order.np_ttn.contains(digits)]
    return or_(*options)


class OrdersView(ShopView):
    name = "Замовлення"
    icon = "fa-solid fa-receipt"

    @expose("/orders", methods=["GET", "POST"])
    async def orders(self, request: Request):
        async with self.session_maker() as session:
            if request.method == "POST":  # відмітити проведені в Торгсофті
                ids = _ids(await request.form())
                await session.execute(update(Order).where(Order.id.in_(ids)).values(in_torgsoft=True))
                await session.commit()
                _notice(request, f"Відмічено як проведені в Торгсофті: {len(ids)}")
                return _go(request, "orders", "stage=torgsoft")
            q = request.query_params.get("q", "").strip()[:100]
            stages = STAGES | EXTRA_STAGES
            stage = request.query_params.get("stage", "")
            if stage not in stages:
                stage = "all" if q else "active"
            where = [stages[stage][1]] + ([_order_search(q)] if q else [])
            counts = {
                key: await session.scalar(select(func.count()).select_from(Order).where(cond)) or 0
                for key, (_label, cond) in stages.items()
            }
            total = await session.scalar(select(func.count()).select_from(Order).where(*where)) or 0
            page = max(1, _number(request.query_params.get("page")))
            rows = list(
                await session.scalars(
                    select(Order).where(*where).options(selectinload(Order.items))
                    .order_by(Order.id.desc()).limit(PER_PAGE).offset((page - 1) * PER_PAGE)
                )
            )
        ctx = {
            "orders": rows, "total": total, "q": q, "stage": stage, "counts": counts,
            "tabs": {k: v[0] for k, v in STAGES.items()},
            "extra": {k: v[0] for k, v in EXTRA_STAGES.items() if counts[k] or k == stage},
            "next_step": next_step, "pages": _pages(request, page, total),
        }
        return await self.render(request, "manager/orders.html", ctx)


class OrderPageView(ShopView):
    name = "Замовлення: сторінка"

    def is_visible(self, request: Request) -> bool:
        return False

    @expose("/orders/{order_id:int}", methods=["GET", "POST"])
    async def order_page(self, request: Request):
        order_id = int(request.path_params["order_id"])
        async with self.session_maker() as session:
            query = select(Order).where(Order.id == order_id).options(selectinload(Order.items), selectinload(Order.payments))
            if request.method == "POST":
                # Блокуємо рядок: два натискання чи оплата від банку не зміняться місцями посередині.
                order = await session.scalar(query.with_for_update().execution_options(populate_existing=True))
            else:
                order = await session.scalar(query)
            if order is None:
                return _go(request, "orders")
            if request.method == "POST":
                try:
                    letter = await self._change(session, order, await request.form())
                except ChangeError as e:
                    await session.rollback()
                    _notice(request, errors=[str(e)])
                else:
                    await session.commit()
                    _notice(request, "Збережено")
                    await write_to_customer(order, **letter)
                return _go(request, "order_page", order_id=order_id)

            variant_ids = [i.variant_id for i in order.items if i.variant_id]
            variants = await session.scalars(
                select(Variant).where(Variant.id.in_(variant_ids)).options(selectinload(Variant.product).selectinload(Product.images))
            )
            others = await session.scalar(
                select(func.count()).select_from(Order).where(Order.customer_phone == order.customer_phone, Order.id != order.id)
            )
        ctx = {
            "order": order, "variants": {v.id: v for v in variants}, "photo": _photo, "step": next_step(order), "others": others,
            "statuses": {k.value: status_label(k, order.delivery_method, order.payment_method) for k in ORDER_STATUS_LABELS},
            "payment_labels": PAYMENT_STATUS_LABELS, "site_url": f"{settings.site_url.rstrip('/')}/order/{order.token}",
        }
        return await self.render(request, "manager/order.html", ctx)

    async def _change(self, session: AsyncSession, order: Order, form: FormData) -> dict:
        new_status, old_ttn = None, order.np_ttn
        if "np_ttn" in form:
            order.np_ttn = clean_ttn(form["np_ttn"])
        if form.get("action") == "status":
            to = str(form.get("to"))
            if to not in ORDER_STATUS_LABELS:
                raise ChangeError("Невідомий статус")
            if form.get("from") != order.status:
                raise ChangeError("Замовлення вже змінилося, поки сторінка була відкрита. Перевірте статус і натисніть ще раз")
            if to != order.status:
                for note in await move(session, order, to):
                    order.manager_note = stock.add_note(order.manager_note, note)
                order.status = new_status = to
        elif form.get("action") == "details":
            order.manager_note = str(form.get("manager_note") or "").strip()[:5000]
            order.in_torgsoft = form.get("in_torgsoft") == "on"
        return {"new_status": new_status, "new_ttn": bool(order.np_ttn) and order.np_ttn != old_ttn}


# ---------- Товари ----------

IN_STOCK = Product.variants.any(Variant.stock > 0)
SHOWS = {
    "all": ("Усі", Product.id > 0),
    "site": ("На сайті", Product.is_published.is_(True)),
    "hidden": ("Приховані", Product.is_published.is_(False)),
    "no_photo": ("Без фото", ~Product.images.any()),
    "low": ("Закінчуються", Product.variants.any(Variant.stock.between(1, 2))),
    "out": ("Немає в наявності", ~IN_STOCK),
    "hidden_stock": ("Є на складі, але приховані", dashboard.HIDDEN_IN_STOCK),
    "site_no_photo": ("На сайті без фото", dashboard.NO_PHOTO),
}
MAIN_SHOWS = ("all", "site", "hidden", "no_photo", "low", "out")


def _photo(product: Product) -> str | None:
    return media.thumb_url(product.images[0].url) if product.images else None


def _plain(value: Decimal | None) -> str:
    """Ціна для поля введення: 599, 99.5."""
    return "" if value is None else f"{value:.2f}".removesuffix(".00")


def _price(raw) -> Decimal:
    try:
        value = Decimal(str(raw).replace(",", ".").replace(" ", "").replace("\xa0", ""))
    except InvalidOperation:
        raise ValueError("ціна має бути числом, наприклад 599 або 99,50") from None
    if not value.is_finite() or not 0 < value < 10_000_000:
        raise ValueError("ціна має бути більшою за нуль")
    return value.quantize(Decimal("0.01"))


def _stock(raw) -> int:
    text = str(raw).strip()
    if not (text.isascii() and text.isdigit()) or len(text) > 7:
        raise ValueError("залишок має бути цілим числом від 0")
    return int(text)


def _apply_numbers(variant: Variant, form: FormData, label: str) -> tuple[bool, list[str]]:
    """Ціна й залишок з форми. Пишемо лише те, що менеджер справді змінив: поки сторінка відкрита,
    товар могли купити, і старе число зі сторінки не має затерти нове."""
    changed, errors = False, []
    for field, read in (("price", _price), ("stock", _stock)):
        key = f"{field}_{variant.id}"
        raw, was = form.get(key), form.get(f"was_{key}")
        if raw is None or was is None or str(raw).strip() == str(was):
            continue
        try:
            value = read(raw)
            if field == "stock" and _stock(was) != variant.stock:
                raise ValueError(f"залишок уже змінився (зараз {variant.stock}) — перевірте й впишіть ще раз")
        except ValueError as e:
            errors.append(f"{label}: {e}")
            continue
        setattr(variant, field, value)
        changed = True
    return changed, errors


async def _categories(session: AsyncSession) -> list[tuple[int, str]]:
    """Розділи з підкатегоріями для списку вибору: «Канцелярія», «Канцелярія → Ручки гелеві»."""
    rows = list(await session.scalars(select(Category).order_by(Category.sort_order, Category.name)))
    known = {c.id for c in rows}
    result = []

    def add(parent: int | None, prefix: str, depth: int) -> None:
        for c in rows:
            top = parent is None and (c.parent_id is None or c.parent_id not in known)
            if (top or (parent is not None and c.parent_id == parent)) and depth < 5:
                result.append((c.id, prefix + c.name))
                add(c.id, f"{prefix}{c.name} → ", depth + 1)

    add(None, "", 0)
    return result


def _product_search(q: str):
    words = [Product.name_search.contains(w, autoescape=True) for w in q.casefold().split()]
    code = or_(Variant.sku.icontains(q, autoescape=True), Variant.barcode.contains(q, autoescape=True))
    return or_(and_(*words), Product.brand.icontains(q, autoescape=True), Product.variants.any(code))


class ProductsView(ShopView):
    name = "Товари"
    icon = "fa-solid fa-bag-shopping"

    @expose("/products", methods=["GET", "POST"])
    async def products(self, request: Request):
        async with self.session_maker() as session:
            if request.method == "POST":
                form = await request.form()
                if form.get("action") == "bulk":
                    await self._bulk(request, session, form)
                else:
                    await self._save(request, session, form)
                return _go(request, "products", request.url.query)

            categories = await _categories(session)
            params = request.query_params
            q = params.get("q", "").strip()[:100]
            show = params.get("show", "all")
            show = show if show in SHOWS else "all"
            category = _number(params.get("category"), 0)
            where = [SHOWS[show][1]]
            if q:
                where.append(_product_search(q))
            if category:
                inside = select(Category.id).where(or_(Category.id == category, Category.parent_id == category))
                where.append(Product.category_id.in_(inside))
            elif params.get("category") == "none":
                where.append(Product.category_id.is_(None))
            total = await session.scalar(select(func.count()).select_from(Product).where(*where)) or 0
            page = max(1, _number(params.get("page")))
            rows = list(
                await session.scalars(
                    select(Product).where(*where)
                    .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category))
                    .order_by(Product.name, Product.id).limit(PER_PAGE).offset((page - 1) * PER_PAGE)
                )
            )
        ctx = {
            "products": rows, "total": total, "q": q, "show": show, "category": category or params.get("category", ""),
            "categories": categories, "tabs": {k: v[0] for k, v in SHOWS.items() if k in MAIN_SHOWS or k == show},
            "photo": _photo, "plain": _plain, "pages": _pages(request, page, total),
        }
        return await self.render(request, "manager/products.html", ctx)

    async def _save(self, request: Request, session: AsyncSession, form: FormData) -> None:
        ids = {int(k.rsplit("_", 1)[1]) for k in form if k.startswith("was_") and k.rsplit("_", 1)[1].isdecimal()}
        variants = await session.scalars(
            select(Variant).where(Variant.id.in_(ids)).order_by(Variant.id).options(selectinload(Variant.product)).with_for_update()
        )
        saved, errors = 0, []
        for v in variants:
            changed, problems = _apply_numbers(v, form, v.product.name[:40])
            saved += changed
            errors += problems
        await session.commit()
        _notice(request, f"Збережено. Змінено позицій: {saved}" if saved or not errors else "", errors)

    async def _bulk(self, request: Request, session: AsyncSession, form: FormData) -> None:
        ids, what = _ids(form), str(form.get("bulk") or "")
        if not ids or not what:
            return _notice(request, errors=["відмітьте товари галочками й оберіть дію"])
        errors = []
        if what == "show":
            done = await publish.publish(session, ids)
            left = await session.scalar(
                select(func.count()).select_from(Product).where(Product.id.in_(ids), Product.is_published.is_(False))
            )
            if left:
                errors = [f"товарів без ціни не показано на сайті: {left}"]
        else:
            values: dict = {"hide": {"is_published": False}, "feature": {"is_featured": True}, "unfeature": {"is_featured": False}}.get(what, {})
            if what.startswith("category:"):
                cid = _number(what.removeprefix("category:"), 0)
                values = {"category_id": cid} if await session.get(Category, cid) else {}
            if not values:
                return _notice(request, errors=["такої дії немає"])
            done = (await session.execute(update(Product).where(Product.id.in_(ids)).values(**values))).rowcount
            await session.commit()
        _notice(request, f"Готово. Товарів: {done}", errors)


def _text(form: FormData, key: str, limit: int) -> str:
    return str(form.get(key) or "").strip()[:limit]


def _specs(raw: str) -> list[dict[str, str]]:
    """Рядки «Назва: значення»."""
    result = []
    for line in raw.splitlines():
        name, _, value = line.partition(": ") if ": " in line else line.partition(":")
        if name.strip() and value.strip():
            result.append({"name": name.strip()[:200], "value": value.strip()[:500]})
    return result


class ProductPageView(ShopView):
    name = "Товар: сторінка"

    def is_visible(self, request: Request) -> bool:
        return False

    @expose("/products/{product_id:int}", methods=["GET", "POST"])
    async def product_page(self, request: Request):
        product_id = int(request.path_params["product_id"])
        form, errors = None, []
        async with self.session_maker() as session:
            query = (
                select(Product).where(Product.id == product_id)
                .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category), selectinload(Product.spin_files))
            )
            product = await session.scalar(query)
            if product is None:
                return _go(request, "products")
            if request.method == "POST":
                form = await request.form()
                if form.get("action") in spin.ACTIONS:
                    done, errors = await spin.change(form, session, product)
                    _notice(request, done, errors)
                    return _go(request, "product_page", product_id=product_id)
                if form.get("action") != "save":
                    errors = await change_photos(form, session, product)
                    _notice(request, "" if errors else "Фото збережено", errors)
                    return _go(request, "product_page", product_id=product_id)
                errors = await self._save(session, product, form)
                if not errors:
                    await session.commit()
                    _notice(request, "Збережено")
                    return _go(request, "product_page", product_id=product_id)
                await session.rollback()
                product = await session.scalar(query.execution_options(populate_existing=True))
            categories = await _categories(session)

        def val(key: str, saved) -> str:
            """Після помилки — те, що менеджер уже набрав, інакше — збережене."""
            return str(form.get(key) or "") if form is not None else ("" if saved is None else str(saved))

        def checked(key: str, saved: bool) -> bool:
            return form.get(key) == "on" if form is not None else saved

        ctx = {
            "p": product, "categories": categories, "val": val, "checked": checked, "plain": _plain, "errors": errors,
            "specs": "\n".join(f"{s['name']}: {s['value']}" for s in product.specs or []),
            "frames": [f.url for f in product.spin_files if f.kind == "frame"],
            "model": next((f.url for f in product.spin_files if f.kind == "model"), None),
            "model_mb": spin.max_model_bytes() // spin.MB,
            "variant_names": {v.id: str(v) for v in product.variants},
            "site_url": f"{settings.site_url.rstrip('/')}/product/{product.slug}",
        }
        return await self.render(request, "manager/product.html", ctx)

    async def _save(self, session: AsyncSession, product: Product, form: FormData) -> list[str]:
        errors = []
        if name := _text(form, "name", 500):
            product.name = name
        else:
            errors.append("впишіть назву товару")
        category_id = _number(form.get("category_id"), 0)
        product.category_id = category_id if category_id and await session.get(Category, category_id) else None
        product.brand = _text(form, "brand", 100) or None
        product.description = _text(form, "description", 20_000)
        video = _text(form, "video_url", 300)
        if video and not video.startswith("https://"):
            errors.append("посилання на відео має починатися з https://")
        product.video_url = video or None
        product.specs = _specs(str(form.get("specs") or ""))
        product.is_featured = form.get("is_featured") == "on"

        # Залишок читаємо під замком: у цю мить товар можуть купувати.
        locked = await session.scalars(
            select(Variant).where(Variant.product_id == product.id).order_by(Variant.id).with_for_update()
            .execution_options(populate_existing=True)
        )
        for v in locked:
            errors += _apply_numbers(v, form, str(v))[1]
            if f"sku_{v.id}" not in form:
                continue  # варіант додали, поки сторінка була відкрита
            v.sku, v.barcode = _text(form, f"sku_{v.id}", 30) or None, _text(form, f"barcode_{v.id}", 40) or None
            v.color, v.size = _text(form, f"color_{v.id}", 50) or None, _text(form, f"size_{v.id}", 20) or None
            try:
                old = _text(form, f"old_price_{v.id}", 20)
                v.old_price = _price(old) if old else None
                if v.old_price is not None and v.old_price <= v.price:
                    raise ValueError("стара ціна має бути більшою за нову")
            except ValueError as e:
                errors.append(f"{v}: {e}")
        if any(_text(form, f"{f}_new", 50) for f in ("color", "size", "price", "sku")):
            try:
                product.variants.append(Variant(
                    color=_text(form, "color_new", 50) or None, size=_text(form, "size_new", 20) or None,
                    sku=_text(form, "sku_new", 30) or None, price=_price(form.get("price_new")), stock=_stock(form.get("stock_new") or "0"),
                ))
            except ValueError as e:
                errors.append(f"новий варіант: {e}")

        product.is_published = form.get("is_published") == "on"
        if product.is_published and not publish.has_price(product):
            errors.append("без ціни товар не можна показати на сайті")
        return errors


class NewProductView(ShopView):
    name = "Новий товар"

    def is_visible(self, request: Request) -> bool:
        return False

    @expose("/products/new", methods=["GET", "POST"])
    async def new_product(self, request: Request):
        form = await request.form() if request.method == "POST" else FormData()
        errors = []
        async with self.session_maker() as session:
            if request.method == "POST":
                name = _text(form, "name", 500)
                if not name:
                    errors.append("впишіть назву товару")
                variant = Variant(sku=_text(form, "sku", 30) or None)
                for field, read in (("price", _price), ("stock", _stock)):
                    try:
                        setattr(variant, field, read(form.get(field) or ""))
                    except ValueError as e:
                        errors.append(str(e))
                if not errors:
                    slug = base = slugify(name)
                    n = 2
                    while await session.scalar(select(Product.id).where(Product.slug == slug)):
                        slug, n = f"{base}-{n}", n + 1
                    category_id = _number(form.get("category_id"), 0)
                    product = Product(
                        name=name, slug=slug, variants=[variant],
                        category_id=category_id if category_id and await session.get(Category, category_id) else None,
                    )
                    session.add(product)
                    await session.commit()
                    _notice(request, "Товар створено. Додайте фото й увімкніть «Показувати на сайті»")
                    return _go(request, "product_page", product_id=product.id)
            categories = await _categories(session)
        return await self.render(request, "manager/new_product.html", {"form": form, "errors": errors, "categories": categories})


async def change_photos(form: FormData, session: AsyncSession, product: Product) -> list[str]:
    """Додати, видалити або переставити фото товару. Повертає помилки."""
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
        elif action == "first":
            images.insert(0, images.pop(index))
        elif action == "up" and index > 0:
            images[index - 1], images[index] = images[index], images[index - 1]
        elif action == "down" and index < len(images) - 1:
            images[index + 1], images[index] = images[index], images[index + 1]

    for order, image in enumerate(images):  # перше фото — головне на сайті
        image.sort_order = order
    await session.commit()
    return errors
