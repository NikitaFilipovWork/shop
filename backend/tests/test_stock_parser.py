"""Читання файла залишків з Торгсофту: Excel-звіт або CSV (TSGoods.trs).

Справжнього файла від магазину ще немає, тому колонки шукаємо за назвою
(українською, російською або як у полях Торгсофту) і рядок заголовків — серед перших рядків.
"""

import io
from decimal import Decimal

import pytest
from openpyxl import Workbook

from app.stock_import.parser import ImportFormatError, parse, read_rows

D = Decimal


def xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_excel_report_with_title_rows():
    content = xlsx(
        [
            ["Стан складу на 21.12.2026"],
            [],
            ["Код товару", "Артикул", "Штрихкод", "Назва товару", "Колір", "Розмір", "Роздрібна ціна, грн", "Залишок"],
            [501, "K-1", 4820000000017, "Рюкзак Kite", "Синій", "15 л", 2399, 3],
            [502, "K-2", None, "Рюкзак Kite", "Чорний", "15 л", "2 399,50", "0"],
        ]
    )

    parsed = parse(read_rows("stan.xlsx", content))

    assert parsed.errors == []
    first, second = parsed.items
    assert (first.line, first.torgsoft_id, first.sku, first.barcode) == (4, 501, "K-1", "4820000000017")
    assert (first.name, first.color, first.size, first.price, first.stock) == ("Рюкзак Kite", "Синій", "15 л", D("2399"), 3)
    assert (second.price, second.stock, second.barcode) == (D("2399.50"), 0, None)


def test_real_torgsoft_stock_report():
    """Формат справжнього звіту «Стан складу» з Торгсофту (грудень 2026)."""
    content = xlsx(
        [
            ['Стан складу "Магазин 1"'],
            ["Стан складу"],
            ["№", "Назва товару", "Штрих-код", "Ціна роздрібна", "Ціна зі знижкою", "Кількість", "Од. вим.",
             "Собівартість", "Артикул", "Склад", "Ціна опту", "Розмір", "Колір", "Код товару", "Код фото"],
            [1, "Бейдж-слайдер GF25-450", "4063276230119", 122, 110, 10, None,
             31.13, "GF25-450", "Магазин 1", 0, None, None, None, 20],
            [],
            [" Сформовано:  21.12.2026 23:19:54"],  # підпис внизу звіту — не товар
        ]
    )

    parsed = parse(read_rows("Стан складу 21.12.2026.xlsx", content))

    assert parsed.errors == []
    [item] = parsed.items
    assert (item.line, item.torgsoft_id, item.sku, item.barcode) == (4, None, "GF25-450", "4063276230119")
    assert (item.price, item.stock) == (D("122"), 10)


def test_torgsoft_csv_tsgoods():
    text = (
        "GoodID;GoodName;Articul;Barcode;RetailPrice;WarehouseQuantity;Color;TheSize;ModelGoodID\n"
        "501;Рюкзак Kite;K-1;4820000000017;2399.00;3;Синій;15 л;77\n"
    )
    content = "\ufeff".encode() + text.encode()  # UTF-8 з BOM, як пише Торгсофт

    [item] = parse(read_rows("TSGoods.trs", content)).items

    assert (item.torgsoft_id, item.model_id, item.price, item.stock) == (501, 77, D("2399.00"), 3)


def test_csv_in_windows_1251():
    content = "Артикул;Остаток\nK-1;4\n".encode("cp1251")

    [item] = parse(read_rows("report.csv", content)).items

    assert (item.sku, item.stock) == ("K-1", 4)


@pytest.mark.parametrize(
    "headers",
    [
        ["GoodID", "WarehouseQuantity"],
        ["Код товара", "Остаток"],
        ["код", "Кількість"],
        ["Штрих-код", "К-сть"],
    ],
)
def test_header_synonyms(headers):
    parsed = parse([headers, ["4820000000017" if "Штрих" in headers[0] else "501", "2"]])
    assert len(parsed.items) == 1
    assert parsed.items[0].stock == 2


def test_quantity_formats():
    parsed = parse([["Артикул", "Залишок"], ["A", 3.0], ["B", "5,000"], ["C", None], ["D", -2]])

    assert [i.stock for i in parsed.items] == [3, 5, 0, 0]


def test_bad_rows_reported_with_line_numbers():
    parsed = parse(
        [
            ["Артикул", "Назва", "Залишок", "Ціна"],
            ["A", "Пенал", "багато", 100],
            [None, "Без коду", 1, 100],
            ["B", "Пенал", 1, "дорого"],
            [None, None, None, None],  # порожній рядок — просто пропускаємо
            [None, "Разом", 7, None],  # підсумок звіту — теж
        ]
    )

    assert parsed.items == []
    assert [(e.line, e.message) for e in parsed.errors] == [
        (2, "Залишок «багато» — не число"),
        (3, "Немає коду товару, артикулу чи штрихкоду"),
        (4, "Ціна «дорого» — не число"),
    ]


def test_file_without_needed_columns():
    with pytest.raises(ImportFormatError, match="Залишок"):
        parse([["Назва", "Ціна"], ["Пенал", 100]])


def test_unsupported_file_type():
    with pytest.raises(ImportFormatError, match="xlsx"):
        read_rows("stan.xls", b"old excel")
