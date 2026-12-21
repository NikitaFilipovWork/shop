"""Читання файла залишків: Excel (.xlsx) або CSV (.csv, TSGoods.trs).

Колонки шукаємо за назвою заголовка (укр./рос./поля Торгсофту), а рядок заголовків —
серед перших 30 рядків: у звітах Торгсофту зверху буває назва звіту й дата.
"""

import csv
import io
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook


class ImportFormatError(Exception):
    """Файл не вдалося прочитати як таблицю залишків."""


# Поле → можливі заголовки (вже нормалізовані: малі літери, без «, грн» і дужок).
COLUMNS: dict[str, set[str]] = {
    "torgsoft_id": {"goodid", "код товару", "код товара", "код", "id товару", "id"},
    "sku": {"articul", "артикул"},
    "barcode": {"barcode", "штрихкод", "штрих-код", "штрих код"},
    "name": {"goodname", "назва", "назва товару", "найменування", "наименование", "название", "товар"},
    "color": {"color", "колір", "цвет"},
    "size": {"thesize", "розмір", "размер"},
    "model_id": {"modelgoodid", "модель", "код моделі", "код модели"},
    "price": {"retailprice", "роздрібна ціна", "розничная цена", "ціна роздрібна", "ціна", "цена"},
    "stock": {
        "warehousequantity", "залишок", "остаток", "залишок на складі", "остаток на складе",
        "кількість", "количество", "к-сть", "кол-во",
    },
}
IDENTIFIERS = ("torgsoft_id", "sku", "barcode")
TOTAL_WORDS = {"разом", "всього", "итого", "всего"}
HEADER_SEARCH_ROWS = 30


@dataclass
class StockRow:
    line: int  # номер рядка у файлі (як бачить людина в Excel)
    torgsoft_id: int | None = None
    sku: str | None = None
    barcode: str | None = None
    name: str | None = None
    color: str | None = None
    size: str | None = None
    model_id: int | None = None
    price: Decimal | None = None
    stock: int = 0


@dataclass
class RowError:
    line: int
    message: str


@dataclass
class ParsedFile:
    items: list[StockRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    columns: dict[str, str] = field(default_factory=dict)  # поле → заголовок у файлі


# ---------- читання файла ----------


def read_rows(filename: str, content: bytes) -> list[list]:
    ext = Path(filename).suffix.lower()
    if ext == ".xlsx":
        try:
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as e:  # openpyxl кидає різні винятки на пошкоджений файл
            raise ImportFormatError(f"Не вдалося відкрити Excel-файл: {e}") from e
        return [list(row) for row in wb.worksheets[0].iter_rows(values_only=True)]
    if ext in (".csv", ".trs", ".txt"):
        return _read_csv(content)
    raise ImportFormatError("Підтримуються файли .xlsx (Excel) і .csv / .trs. Старий .xls збережіть як .xlsx.")


def _read_csv(content: bytes) -> list[list]:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover — cp1251 декодує будь-які байти
        raise ImportFormatError("Не вдалося визначити кодування файла")
    try:
        delimiter = csv.Sniffer().sniff(text[:4096], delimiters=";,\t").delimiter
    except csv.Error:
        delimiter = ";"
    return [row for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


# ---------- розбір ----------


def _norm_header(value) -> str:
    text = str(value or "").casefold().replace("ё", "е")
    text = re.sub(r"\(.*?\)", "", text).split(",")[0]
    return re.sub(r"\s+", " ", text).strip(" .:")


def _find_header(rows: list[list]) -> tuple[int, dict[str, int]]:
    for index, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        found: dict[str, int] = {}
        for col, cell in enumerate(row):
            header = _norm_header(cell)
            for fieldname, names in COLUMNS.items():
                if header in names and fieldname not in found:
                    found[fieldname] = col
                    break
        if "stock" in found and any(k in found for k in IDENTIFIERS):
            return index, found
    raise ImportFormatError(
        "Не знайдено рядок заголовків. Потрібні колонки «Залишок» (або «Кількість») "
        "і хоча б одна з: «Код товару», «Артикул», «Штрихкод»."
    )


def _text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    return text or None


def _number(value) -> Decimal | None:
    text = _text(value)
    if text is None:
        return None
    text = text.replace("\u00a0", "").replace(" ", "").replace(",", ".")
    try:
        return Decimal(text)
    except InvalidOperation:
        raise ValueError from None


def parse(rows: list[list]) -> ParsedFile:
    header_index, cols = _find_header(rows)
    result = ParsedFile(columns={f: str(rows[header_index][i]) for f, i in cols.items()})

    for index in range(header_index + 1, len(rows)):
        row = rows[index]
        line = index + 1

        def cell(fieldname: str, row=row):
            col = cols.get(fieldname)
            return row[col] if col is not None and col < len(row) else None

        if all(_text(v) is None for v in row):
            continue
        item = StockRow(
            line=line,
            sku=_text(cell("sku")),
            barcode=_text(cell("barcode")),
            name=_text(cell("name")),
            color=_text(cell("color")),
            size=_text(cell("size")),
        )
        if not any(_text(cell(k)) for k in IDENTIFIERS):
            # Без назви й кількості — службовий рядок звіту («Сформовано: дата»), не товар.
            is_note = item.name is None and _text(cell("stock")) is None
            if not is_note and (item.name or "").casefold() not in TOTAL_WORDS:
                result.errors.append(RowError(line, "Немає коду товару, артикулу чи штрихкоду"))
            continue

        problem = None
        for fieldname, label in (("torgsoft_id", "Код товару"), ("model_id", "Код моделі")):
            try:
                value = _number(cell(fieldname))
                setattr(item, fieldname, int(value) if value is not None else None)
            except ValueError:
                problem = problem or f"{label} «{_text(cell(fieldname))}» — не число"
        try:
            stock = _number(cell("stock"))
            item.stock = max(0, int(stock)) if stock is not None else 0
        except ValueError:
            problem = problem or f"Залишок «{_text(cell('stock'))}» — не число"
        try:
            item.price = _number(cell("price"))
        except ValueError:
            problem = problem or f"Ціна «{_text(cell('price'))}» — не число"

        if problem:
            result.errors.append(RowError(line, problem))
        else:
            result.items.append(item)
    return result
