"""Застосування файла залишків до бази: оновити залишок і ціну, додати нові товари прихованими."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models import Product, Variant
from app.stock_import.parser import StockRow, parse
from app.stock_import.service import import_stock
from app.text import slugify

D = Decimal


async def all_variants(session) -> list[Variant]:
    session.expire_all()
    return list(await session.scalars(select(Variant).options(selectinload(Variant.product)).order_by(Variant.id)))


async def existing(make_product):
    return await make_product(
        "Рюкзак Kite",
        slug="kite",
        variants=[
            {"sku": "K-1", "barcode": "4820000000017", "torgsoft_id": 501, "color": "Синій", "price": D("2399"), "stock": 3},
            {"sku": "K-2", "color": "Чорний", "price": D("2399"), "stock": 0},
            {"sku": "OLD", "color": "Сірий", "price": D("999"), "stock": 4},
        ],
    )


def parsed(*rows: StockRow):
    from app.stock_import.parser import ParsedFile

    return ParsedFile(items=list(rows))


async def test_updates_stock_and_price_by_code_sku_or_barcode(session, make_product):
    await existing(make_product)

    report = await import_stock(
        session,
        parsed(
            StockRow(line=2, torgsoft_id=501, stock=7, price=D("2499")),  # за кодом Торгсофту
            StockRow(line=3, sku="K-2", stock=2),  # за артикулом, ціни у файлі немає
        ),
        apply=True,
    )

    k1, k2, old = await all_variants(session)
    assert (k1.stock, k1.price) == (7, D("2499"))
    assert (k2.stock, k2.price) == (2, D("2399"))
    assert old.stock == 4  # товару немає у файлі — не чіпаємо
    assert report.updated == 2
    assert report.created_products == 0
    changes = {c.label: c for c in report.changes}
    assert changes["Рюкзак Kite / Синій"].stock == (3, 7)
    assert changes["Рюкзак Kite / Синій"].price == (D("2399"), D("2499"))
    assert changes["Рюкзак Kite / Чорний"].price is None


async def test_match_by_barcode_links_torgsoft_code(session, make_product):
    await existing(make_product)

    await import_stock(session, parsed(StockRow(line=2, barcode="4820000000017", torgsoft_id=501, stock=1)), apply=True)
    await import_stock(session, parsed(StockRow(line=2, sku="K-2", torgsoft_id=502, stock=1)), apply=True)

    k1, k2, _ = await all_variants(session)
    assert k1.stock == 1
    assert k2.torgsoft_id == 502  # запам'ятали код Торгсофту — наступного разу знайдемо за ним


async def test_dry_run_changes_nothing(session, make_product):
    await existing(make_product)

    report = await import_stock(
        session,
        parsed(StockRow(line=2, sku="K-1", stock=9), StockRow(line=3, sku="NEW", name="Пенал", price=D("250"), stock=1)),
        apply=False,
    )

    assert report.updated == 1
    assert report.created_products == 1
    assert report.applied is False
    variants = await all_variants(session)
    assert [v.stock for v in variants] == [3, 0, 4]
    assert await session.scalar(select(Product).where(Product.name == "Пенал")) is None


async def test_unchanged_rows_are_counted_not_listed(session, make_product):
    await existing(make_product)

    report = await import_stock(session, parsed(StockRow(line=2, sku="K-1", stock=3, price=D("2399.00"))), apply=True)

    assert report.updated == 0
    assert report.unchanged == 1
    assert report.changes == []


async def test_new_goods_created_hidden_and_grouped_by_model(session, make_product):
    report = await import_stock(
        session,
        parsed(
            StockRow(line=2, torgsoft_id=601, model_id=60, sku="T-1", name="Термос Axent 500 мл", color="Сірий", size="500 мл", price=D("599"), stock=2),
            StockRow(line=3, torgsoft_id=602, model_id=60, sku="T-2", name="Термос Axent 500 мл", color="Чорний", size="500 мл", price=D("599"), stock=0),
            StockRow(line=4, torgsoft_id=700, sku="P-1", name="Пенал Kite", price=D("250"), stock=5),
        ),
        apply=True,
    )

    assert report.created_products == 2
    assert report.created_variants == 3
    products = {p.name: p for p in await session.scalars(select(Product).options(selectinload(Product.variants)))}
    termos = products["Термос Axent 500 мл"]
    assert termos.is_published is False  # що продавати на сайті, вирішує менеджер
    assert termos.torgsoft_model_id == 60
    assert termos.slug == "termos-axent-500-ml"
    assert [(v.color, v.torgsoft_id, v.stock) for v in termos.variants] == [("Сірий", 601, 2), ("Чорний", 602, 0)]
    assert products["Пенал Kite"].variants[0].price == D("250")


async def test_new_goods_attach_to_existing_model(session, make_product):
    product = await make_product("Термос", slug="termos", torgsoft_model_id=60, variants=[{"torgsoft_id": 601, "price": D("599"), "stock": 1}])

    await import_stock(session, parsed(StockRow(line=2, torgsoft_id=602, model_id=60, name="Термос", color="Чорний", price=D("599"), stock=4)), apply=True)

    variants = await all_variants(session)
    assert [(v.product_id, v.torgsoft_id, v.stock) for v in variants] == [(product.id, 601, 1), (product.id, 602, 4)]


async def test_unique_slugs(session, make_product):
    await make_product("Пенал", slug="penal")

    await import_stock(session, parsed(StockRow(line=2, sku="X-1", name="Пенал", price=D("1"), stock=1)), apply=True)

    slugs = sorted(await session.scalars(select(Product.slug)))
    assert slugs == ["penal", "penal-2"]


async def test_unknown_row_without_name_or_price_is_reported(session, make_product):
    await existing(make_product)

    report = await import_stock(
        session,
        parsed(StockRow(line=5, sku="MISSING", stock=1), StockRow(line=6, sku="NOPRICE", name="Щось", stock=1)),
        apply=True,
    )

    assert [(e.line, e.message) for e in report.errors] == [
        (5, "Товар «MISSING» не знайдено, а назви у файлі немає — не можу додати"),
        (6, "Новий товар «Щось» без ціни — не додано"),
    ]


async def test_duplicate_rows_are_summed(session, make_product):
    """Один товар на двох складах — два рядки у звіті."""
    await existing(make_product)

    await import_stock(session, parsed(StockRow(line=2, sku="K-1", stock=2), StockRow(line=3, sku="K-1", stock=5)), apply=True)

    assert (await all_variants(session))[0].stock == 7


async def test_zero_missing(session, make_product):
    await existing(make_product)

    report = await import_stock(session, parsed(StockRow(line=2, sku="K-1", stock=3)), apply=True, zero_missing=True)

    assert [v.stock for v in await all_variants(session)] == [3, 0, 0]
    assert report.zeroed == 1  # «OLD»: був 4, тепер 0 (K-2 і так 0)


async def test_parse_and_import_together(session, make_product):
    await existing(make_product)
    rows = [["Артикул", "Залишок", "Ціна"], ["K-1", 10, 2299]]

    report = await import_stock(session, parse(rows), apply=True)

    assert report.updated == 1
    assert (await all_variants(session))[0].stock == 10


def test_slugify():
    assert slugify("Рюкзак шкільний Kite 15 л") == "riukzak-shkilnyi-kite-15-l"
    assert slugify("Термос «Axent» 0,5 л!") == "termos-axent-0-5-l"
    assert slugify("Щоденник Їжачок") == "shchodennyk-yizhachok"
    assert slugify("???") == "tovar"


async def site_order(session, variant, number, status, taken=1, in_torgsoft=False):
    from app.models import Order, OrderItem

    order = Order(
        number=number, token=number, status=status, customer_name="О", customer_phone="+380671234567",
        delivery_method="pickup", total=D("1"), in_torgsoft=in_torgsoft,
    )
    order.items.append(OrderItem(variant_id=variant.id, product_name="Рюкзак", price=D("1"), qty=taken, taken=taken))
    session.add(order)
    await session.commit()


async def test_site_sales_not_yet_in_torgsoft_are_subtracted(session, make_product):
    """Файл Торгсофту ще не знає про продажі сайту: без цього оплачений товар купили б удруге."""
    k1 = (await existing(make_product)).variants[0]
    await site_order(session, k1, "10001", "paid", taken=2)
    await site_order(session, k1, "10002", "shipped")
    await site_order(session, k1, "10003", "completed", in_torgsoft=True)  # уже проведено — файл це враховує
    await site_order(session, k1, "10004", "cancelled")
    await site_order(session, k1, "10005", "new", taken=0)

    report = await import_stock(session, parsed(StockRow(line=2, sku="K-1", stock=5)), apply=True)

    assert [(r.label, r.qty, r.orders) for r in report.reserved] == [("Рюкзак Kite / Синій", 3, ["10001", "10002"])]
    assert (await all_variants(session))[0].stock == 2  # 5 у файлі − 3 продані на сайті

    again = await import_stock(session, parsed(StockRow(line=2, sku="K-1", stock=5)), apply=True)
    assert again.unchanged == 1  # повторний імпорт того самого файла нічого не псує


async def test_subtracting_never_goes_negative(session, make_product):
    k1 = (await existing(make_product)).variants[0]
    await site_order(session, k1, "10001", "paid", taken=3)
    await import_stock(session, parsed(StockRow(line=2, sku="K-1", stock=1)), apply=True)
    assert (await all_variants(session))[0].stock == 0


# ---------- один артикул на всі кольори моделі ----------


async def test_same_sku_different_barcodes_are_different_goods(session, make_product):
    """У Торгсофті артикул часто один на модель, а кольори розрізняє штрихкод: не склеюємо їх."""
    rows = (
        StockRow(line=2, sku="M-1", barcode="111", name="Пляшка", color="Синя", stock=3, price=D("200")),
        StockRow(line=3, sku="M-1", barcode="222", name="Пляшка", color="Рожева", stock=5, price=D("200")),
    )
    await import_stock(session, parsed(*rows), apply=True)
    assert [(v.color, v.stock) for v in await all_variants(session)] == [("Синя", 3), ("Рожева", 5)]

    rows[0].stock, rows[1].stock = 1, 4
    report = await import_stock(session, parsed(*rows), apply=True)
    assert report.created_variants == 0
    assert [(v.color, v.stock) for v in await all_variants(session)] == [("Синя", 1), ("Рожева", 4)]


async def test_same_sku_distinguished_by_color(session, make_product):
    rows = [
        StockRow(line=2, sku="M-1", name="Пляшка", color="Синя", stock=3, price=D("200")),
        StockRow(line=3, sku="M-1", name="Пляшка", color="Рожева", stock=5, price=D("200")),
    ]
    await import_stock(session, parsed(*rows), apply=True)
    rows[1].stock = 9
    await import_stock(session, parsed(*rows), apply=True)
    assert [(v.color, v.stock) for v in await all_variants(session)] == [("Синя", 3), ("Рожева", 9)]


async def test_new_color_joins_product_with_same_sku(session, make_product):
    await existing(make_product)
    rows = [
        StockRow(line=2, sku="K-1", barcode="4820000000017", name="Рюкзак Kite", color="Синій", stock=3, price=D("2399")),
        StockRow(line=3, sku="K-1", barcode="999", name="Рюкзак Kite", color="М'ятний", stock=2, price=D("2399")),
    ]
    report = await import_stock(session, parsed(*rows), apply=True)
    assert (report.created_products, report.created_variants) == (0, 1)
    assert {v.product.slug for v in await all_variants(session)} == {"kite"}


async def test_ambiguous_sku_is_reported_not_guessed(session, make_product):
    await make_product(
        "Пляшка", slug="p",
        variants=[
            {"sku": "M-1", "barcode": "111", "color": "Синя", "price": D("200"), "stock": 3},
            {"sku": "M-1", "barcode": "222", "color": "Рожева", "price": D("200"), "stock": 5},
        ],
    )
    report = await import_stock(session, parsed(StockRow(line=7, sku="M-1", stock=0)), apply=True)
    assert [v.stock for v in await all_variants(session)] == [3, 5]
    assert report.errors[0].line == 7
    assert "штрихкод" in report.errors[0].message


async def test_changed_barcode_still_matches_by_sku(session, make_product):
    """Один товар з цим артикулом: новий штрихкод — той самий товар, а не дублікат."""
    await existing(make_product)
    report = await import_stock(
        session, parsed(StockRow(line=2, sku="K-1", barcode="777", name="Рюкзак Kite", stock=6, price=D("2399"))), apply=True
    )
    assert report.created_variants == 0
    assert (await all_variants(session))[0].stock == 6
